from __future__ import annotations

import base64
import hmac
import ipaddress
import json
import math
import secrets
import socket
import time
import urllib.parse
import uuid
from typing import Any, Callable, Sequence

import httpx
from pydantic import BaseModel, Field

_REDACTED_RELAY_SECRET = "[REDACTED_RELAY_SECRET]"
_DEFAULT_MAX_RESPONSE_BYTES = 4 * 1024 * 1024
_MIN_TIMEOUT_SECONDS = 0.5
_MAX_TIMEOUT_SECONDS = 60.0

_ALLOWED_HTTP_METHODS: frozenset[str] = frozenset(
    {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"}
)

_STRIPPED_REQUEST_HEADERS: frozenset[str] = frozenset(
    {
        "authorization",
        "x-api-key",
        "cookie",
        "proxy-authorization",
        "host",
        "x-forwarded-host",
        "x-forwarded-for",
        "x-original-url",
        "connection",
        "transfer-encoding",
        "te",
        "upgrade",
        "keep-alive",
    }
)

_STRIPPED_RESPONSE_HEADERS: frozenset[str] = frozenset(
    {"set-cookie", "authorization"}
)

_BLOCKED_SSRF_HOSTS: frozenset[str] = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata.goog",
        "169.254.169.254",
        "100.100.100.200",
        "fd00:ec2::254",
    }
)

_CGNAT_NETWORK = ipaddress.IPv4Network("100.64.0.0/10")


class CredentialRelayError(PermissionError):
    """Raised when a credential relay lease, target, or destination check fails."""


class CredentialTarget(BaseModel):
    """Host-side upstream credential target; secret material is never exposed to sandboxes."""

    name: str
    secret_value: str = Field(..., repr=False)
    allowed_hosts: list[str] = Field(default_factory=list)
    inject_header: str = "Authorization"
    inject_prefix: str = "Bearer "
    tenant_id: str | None = None
    allow_private_ips: bool = False
    allow_http: bool = False
    allowed_ports: list[int] | None = None

    def safe_summary(self) -> dict[str, Any]:
        """Return a sanitized metadata view that never includes `secret_value`."""
        return {
            "name": self.name,
            "allowed_hosts": list(self.allowed_hosts),
            "inject_header": self.inject_header,
            "inject_prefix": self.inject_prefix,
            "tenant_id": self.tenant_id,
            "allow_private_ips": self.allow_private_ips,
            "allow_http": self.allow_http,
            "allowed_ports": list(self.allowed_ports) if self.allowed_ports is not None else None,
        }


class CredentialLease(BaseModel):
    """Short-lived, call-budgeted handle allowing a sandbox to proxy via `CredentialRelay`."""

    lease_id: str
    lease_token: str = Field(..., repr=False)
    target_name: str
    tenant_id: str = "default"
    session_id: str = ""
    allowed_hosts: list[str] = Field(default_factory=list)
    expires_at: float
    max_calls: int = 50
    calls_used: int = 0
    revoked: bool = False


def _normalize_host(host: str) -> str:
    cleaned = host.strip().lower().rstrip(".")
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    return cleaned


def _host_matches_allowlist(hostname: str, allowed_hosts: Sequence[str]) -> bool:
    if not allowed_hosts or not hostname:
        return False
    if hostname.startswith(".") or ".." in hostname or any(c.isspace() for c in hostname):
        return False

    for raw_pattern in allowed_hosts:
        pattern = _normalize_host(raw_pattern)
        if not pattern:
            continue
        if pattern.startswith("*.") and len(pattern) > 2:
            suffix = pattern[1:]  # e.g. ".github.com"
            if hostname.endswith(suffix) and len(hostname) > len(suffix):
                return True
        elif hostname == pattern:
            return True
    return False


def _is_restricted_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return _is_restricted_ip(ip.ipv4_mapped)
        if ip.sixtofour is not None and _is_restricted_ip(ip.sixtofour):
            return True
        if ip.teredo is not None:
            server, client = ip.teredo
            if _is_restricted_ip(server) or _is_restricted_ip(client):
                return True

    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NETWORK:
        return True

    if (
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return True
    return False


def _try_parse_ip_literal(hostname: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    candidate = hostname.split("%", 1)[0]
    try:
        return ipaddress.ip_address(candidate)
    except ValueError:
        pass
    # Catch non-canonical IPv4 notations (decimal/hex/octal/shorthand like 2130706433 or 127.1)
    try:
        packed = socket.inet_aton(candidate)
        return ipaddress.IPv4Address(packed)
    except OSError:
        return None


def _default_dns_resolver(hostname: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ip_str = str(sockaddr[0])
            if ip_str not in ips:
                ips.append(ip_str)
    return ips


def validate_outbound_url(
    url: str,
    *,
    allowed_hosts: Sequence[str] | set[str] | None = None,
    allow_http: bool = False,
    allow_private_ips: bool = False,
    allowed_ports: Sequence[int] | set[int] | frozenset[int] | None = None,
    resolve_dns: bool = True,
    dns_resolver: Callable[[str, int], list[str]] | None = None,
) -> tuple[str, int, list[str]]:
    """
    Validate an outbound URL against SSRF, scheme downgrade, port abuse, and DNS rebinding.

    Returns `(normalized_hostname, port, resolved_ips)` where every IP in `resolved_ips`
    has been verified against `_is_restricted_ip` when `allow_private_ips=False`.
    """
    if not isinstance(url, str) or not url.strip():
        raise CredentialRelayError("Destination URL must be a non-empty string")
    raw_url = url.strip()
    if any(ch in raw_url for ch in ("\r", "\n", "\x00")):
        raise CredentialRelayError("Destination URL contains illegal control characters")

    parsed = urllib.parse.urlparse(raw_url)
    scheme = (parsed.scheme or "").lower()
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if scheme not in allowed_schemes:
        raise CredentialRelayError(
            f"Disallowed URL scheme {scheme!r}; expected one of {sorted(allowed_schemes)}"
        )

    if parsed.username is not None or parsed.password is not None:
        raise CredentialRelayError("Embedded URL credentials are not allowed")

    try:
        raw_port = parsed.port
    except ValueError as exc:
        raise CredentialRelayError("Invalid destination URL port") from exc

    port = raw_port if raw_port is not None else (443 if scheme == "https" else 80)
    eff_allowed_ports = (
        {int(p) for p in allowed_ports}
        if allowed_ports is not None
        else ({80, 443} if allow_http else {443})
    )
    if port not in eff_allowed_ports:
        raise CredentialRelayError(
            f"Disallowed destination port {port}; allowed ports: {sorted(eff_allowed_ports)}"
        )

    raw_hostname = parsed.hostname
    if not raw_hostname:
        raise CredentialRelayError("Destination URL is missing a hostname")

    hostname = _normalize_host(raw_hostname)
    if (
        not hostname
        or hostname.startswith(".")
        or ".." in hostname
        or any(c.isspace() for c in hostname)
    ):
        raise CredentialRelayError("Destination URL has an invalid hostname")

    if allowed_hosts is not None:
        if not _host_matches_allowlist(hostname, list(allowed_hosts)):
            raise CredentialRelayError(f"Host not allowlisted: {hostname!r}")

    parsed_ip = _try_parse_ip_literal(hostname)

    if not allow_private_ips:
        if (
            hostname in _BLOCKED_SSRF_HOSTS
            or hostname.endswith(".localhost")
            or hostname.endswith(".localdomain")
            or hostname.endswith(".metadata.google.internal")
        ):
            raise CredentialRelayError(
                f"SSRF blocked: private or restricted IP ({hostname})"
            )

        if parsed_ip is not None and _is_restricted_ip(parsed_ip):
            raise CredentialRelayError(
                f"SSRF blocked: private or restricted IP ({hostname})"
            )

    resolved_ips: list[str] = []
    if parsed_ip is not None:
        resolved_ips = [str(parsed_ip)]
    elif resolve_dns:
        resolver = dns_resolver or _default_dns_resolver
        try:
            raw_ips = list(resolver(hostname, port))
        except OSError as exc:
            if not allow_private_ips:
                raise CredentialRelayError(
                    f"SSRF blocked: DNS resolution failed for host {hostname!r}: {exc}"
                ) from exc
            raw_ips = []

        if not raw_ips and not allow_private_ips:
            raise CredentialRelayError(
                f"SSRF blocked: DNS resolution returned no addresses for host {hostname!r}"
            )

        for raw_ip in raw_ips:
            ip_str = str(raw_ip).strip()
            try:
                ip_obj = ipaddress.ip_address(ip_str.split("%", 1)[0])
            except ValueError as exc:
                raise CredentialRelayError(
                    f"SSRF blocked: invalid resolved IP {ip_str!r} for host {hostname!r}"
                ) from exc
            if not allow_private_ips and _is_restricted_ip(ip_obj):
                raise CredentialRelayError(
                    f"SSRF blocked: host {hostname!r} resolved to private or restricted IP ({ip_obj})"
                )
            norm_ip = str(ip_obj)
            if norm_ip not in resolved_ips:
                resolved_ips.append(norm_ip)

    return hostname, port, resolved_ips


def _build_pinned_url(url: str, hostname: str, port: int, pinned_ip: str) -> tuple[str, str]:
    parsed = urllib.parse.urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    is_default_port = (scheme == "https" and port == 443) or (scheme == "http" and port == 80)
    ip_host = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
    netloc = ip_host if is_default_port else f"{ip_host}:{port}"
    pinned_url = urllib.parse.urlunparse(
        (
            parsed.scheme,
            netloc,
            parsed.path,
            parsed.params,
            parsed.query,
            parsed.fragment,
        )
    )
    host_header = hostname if is_default_port else f"{hostname}:{port}"
    return pinned_url, host_header


def _secret_scrub_variants(secret: str) -> list[str]:
    if not secret:
        return []
    candidates: set[str] = {
        secret,
        urllib.parse.quote(secret, safe=""),
        urllib.parse.quote_plus(secret),
        json.dumps(secret)[1:-1],
        json.dumps(secret, ensure_ascii=False)[1:-1],
    }
    if len(secret) >= 3:
        raw_bytes = secret.encode("utf-8")
        b64_std = base64.b64encode(raw_bytes).decode("ascii")
        b64_url = base64.urlsafe_b64encode(raw_bytes).decode("ascii")
        candidates.add(b64_std)
        candidates.add(b64_std.rstrip("="))
        candidates.add(b64_url)
        candidates.add(b64_url.rstrip("="))
    return sorted((c for c in candidates if c), key=len, reverse=True)


def _scrub_secret_variants(text: str, secret: str) -> str:
    if not text or not secret:
        return text
    out = text
    for variant in _secret_scrub_variants(secret):
        if variant in out:
            out = out.replace(variant, _REDACTED_RELAY_SECRET)
    return out


class CredentialRelay:
    """
    Zero-trust host-side credential relay gateway (inspired by MOVO plugin-credential-relay.mjs).

    Untrusted MCP plugins and sandboxes receive only a short-lived `(lease_id, lease_token)`
    pair and invoke `proxy_request()`. Upstream secrets remain strictly on the host side,
    are injected only for allowlisted HTTPS destinations with SSRF & DNS-rebinding IP pinning
    protection, and are scrubbed (literal/URL/Base64/JSON-escaped) if echoed back in responses.
    """

    def __init__(
        self,
        http_client: httpx.AsyncClient | None = None,
        *,
        max_response_bytes: int = _DEFAULT_MAX_RESPONSE_BYTES,
        resolve_dns: bool | None = None,
        dns_resolver: Callable[[str, int], list[str]] | None = None,
    ) -> None:
        self._owns_client: bool = http_client is None
        self._client: httpx.AsyncClient = (
            http_client
            if http_client is not None
            else httpx.AsyncClient(follow_redirects=False)
        )
        self._max_response_bytes: int = max(1024, int(max_response_bytes))
        self._dns_resolver = dns_resolver
        self._resolve_dns: bool = (
            bool(resolve_dns)
            if resolve_dns is not None
            else (self._owns_client or dns_resolver is not None)
        )
        self._targets: dict[str, CredentialTarget] = {}
        self._leases: dict[str, CredentialLease] = {}

    def register_secret(self, target: CredentialTarget) -> None:
        """Register or update a host-side credential target."""
        if not target.name or not target.name.strip():
            raise ValueError("CredentialTarget.name must be a non-empty string.")
        if not target.inject_header or not target.inject_header.strip():
            raise ValueError("CredentialTarget.inject_header must be a non-empty string.")
        if any(ch in target.inject_header for ch in ("\r", "\n")):
            raise ValueError("CredentialTarget.inject_header must not contain CRLF characters.")
        self._targets[target.name] = target.model_copy(deep=True)

    def list_targets(self) -> list[dict[str, Any]]:
        """List registered credential targets without exposing `secret_value`."""
        return [target.safe_summary() for target in self._targets.values()]

    def issue_lease(
        self,
        target_name: str,
        *,
        ttl_seconds: float = 300.0,
        max_calls: int = 50,
        session_id: str = "",
        tenant_id: str = "default",
    ) -> CredentialLease:
        """Issue a scoped, time- and call-bounded lease for an existing credential target."""
        self.reap_expired()

        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, (int, float)):
            raise ValueError("ttl_seconds must be a finite number.")
        ttl_float = float(ttl_seconds)
        if not math.isfinite(ttl_float):
            raise ValueError("ttl_seconds must be a finite number.")
        if isinstance(max_calls, bool) or not isinstance(max_calls, int) or max_calls <= 0:
            raise ValueError("max_calls must be a positive integer.")

        target = self._targets.get(target_name)
        if target is None:
            raise CredentialRelayError(f"Unknown credential target: {target_name!r}")
        if target.tenant_id is not None and target.tenant_id != tenant_id:
            raise CredentialRelayError(
                f"Tenant {tenant_id!r} is not authorized to access target {target_name!r}"
            )

        lease = CredentialLease(
            lease_id=f"lease_{uuid.uuid4().hex[:12]}",
            lease_token=secrets.token_urlsafe(24),
            target_name=target.name,
            tenant_id=tenant_id,
            session_id=session_id,
            allowed_hosts=list(target.allowed_hosts),
            expires_at=time.time() + ttl_float,
            max_calls=int(max_calls),
            calls_used=0,
            revoked=False,
        )
        self._leases[lease.lease_id] = lease
        return lease.model_copy(deep=True)

    def revoke_lease(self, lease_id: str) -> bool:
        """Revoke an active lease by ID; returns True if an active lease was revoked."""
        lease = self._leases.get(lease_id)
        if lease is None or lease.revoked:
            return False
        lease.revoked = True
        return True

    def reap_expired(self, now: float | None = None) -> int:
        """Remove expired or revoked leases from memory and return the count removed."""
        current_time = time.time() if now is None else float(now)
        to_remove = [
            lease_id
            for lease_id, lease in self._leases.items()
            if lease.revoked or not math.isfinite(lease.expires_at) or current_time >= lease.expires_at
        ]
        for lease_id in to_remove:
            self._leases.pop(lease_id, None)
        return len(to_remove)

    def _validate_destination(
        self,
        url: str,
        target: CredentialTarget,
        *,
        lease: CredentialLease | None = None,
    ) -> tuple[str, int, list[str]]:
        """Enforce scheme, port, host allowlist, lease scope, and SSRF/DNS checks."""
        hostname, port, resolved_ips = validate_outbound_url(
            url,
            allowed_hosts=target.allowed_hosts,
            allow_http=target.allow_http,
            allow_private_ips=target.allow_private_ips,
            allowed_ports=target.allowed_ports,
            resolve_dns=self._resolve_dns,
            dns_resolver=self._dns_resolver,
        )
        if lease is not None and not _host_matches_allowlist(hostname, lease.allowed_hosts):
            raise CredentialRelayError(
                f"Host {hostname!r} is not permitted by lease {lease.lease_id!r}"
            )
        return hostname, port, resolved_ips

    async def proxy_request(
        self,
        *,
        lease_id: str,
        lease_token: str,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        json_body: Any | None = None,
        content: str | bytes | None = None,
        timeout_seconds: float = 15.0,
        max_response_bytes: int | None = None,
    ) -> dict[str, Any]:
        """Validate lease + destination, inject host secret, proxy request, and scrub response."""
        lease = self._leases.get(lease_id)
        if lease is None:
            raise CredentialRelayError(f"Unknown credential lease: {lease_id!r}")
        if lease.revoked:
            raise CredentialRelayError(f"Credential lease has been revoked: {lease_id!r}")
        if not isinstance(lease_token, str) or not hmac.compare_digest(
            lease.lease_token, lease_token
        ):
            raise CredentialRelayError("Invalid credential lease token")
        if not math.isfinite(lease.expires_at) or time.time() >= lease.expires_at:
            raise CredentialRelayError(f"Credential lease has expired: {lease_id!r}")
        if lease.calls_used >= lease.max_calls:
            raise CredentialRelayError(
                f"Credential lease call budget exhausted: {lease_id!r}"
            )

        target = self._targets.get(lease.target_name)
        if target is None:
            raise CredentialRelayError(
                f"Credential target is no longer registered: {lease.target_name!r}"
            )
        if target.tenant_id is not None and lease.tenant_id != target.tenant_id:
            raise CredentialRelayError(
                f"Tenant {lease.tenant_id!r} is no longer authorized for target {target.name!r}"
            )

        normalized_method = (method or "").strip().upper()
        if normalized_method not in _ALLOWED_HTTP_METHODS:
            raise CredentialRelayError(
                f"Disallowed HTTP method {normalized_method!r}; expected one of {sorted(_ALLOWED_HTTP_METHODS)}"
            )

        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)):
            raise CredentialRelayError("timeout_seconds must be a finite number")
        timeout_val = float(timeout_seconds)
        if not math.isfinite(timeout_val):
            raise CredentialRelayError("timeout_seconds must be a finite number")
        clamped_timeout = min(_MAX_TIMEOUT_SECONDS, max(_MIN_TIMEOUT_SECONDS, timeout_val))

        hostname, port, resolved_ips = self._validate_destination(url, target, lease=lease)

        lease.calls_used += 1

        inject_header_lower = target.inject_header.lower()
        out_headers: dict[str, str] = {}
        if headers:
            for key, value in headers.items():
                key_str = str(key)
                val_str = str(value)
                if any(ch in key_str or ch in val_str for ch in ("\r", "\n")):
                    raise CredentialRelayError("Header names and values must not contain CRLF characters")
                key_lower = key_str.lower()
                if (
                    key_lower in _STRIPPED_REQUEST_HEADERS
                    or key_lower == inject_header_lower
                ):
                    continue
                out_headers[key_str] = val_str
        out_headers[target.inject_header] = f"{target.inject_prefix}{target.secret_value}"

        request_url = url.strip()
        extensions: dict[str, Any] = {}
        parsed_ip = _try_parse_ip_literal(hostname)
        if resolved_ips and parsed_ip is None:
            request_url, host_header = _build_pinned_url(
                request_url, hostname, port, resolved_ips[0]
            )
            out_headers["Host"] = host_header
            extensions["sni_hostname"] = hostname

        req = self._client.build_request(
            normalized_method,
            request_url,
            headers=out_headers,
            json=json_body,
            content=content,
            timeout=clamped_timeout,
            extensions=extensions or None,
        )

        byte_limit = (
            max(1, int(max_response_bytes))
            if max_response_bytes is not None
            else self._max_response_bytes
        )
        resp = await self._client.send(req, stream=True, follow_redirects=False)
        raw_buf = bytearray()
        truncated = False
        try:
            async for chunk in resp.aiter_bytes():
                remaining = byte_limit - len(raw_buf)
                if remaining <= 0:
                    truncated = True
                    break
                if len(chunk) > remaining:
                    raw_buf.extend(chunk[:remaining])
                    truncated = True
                    break
                raw_buf.extend(chunk)
            status_code = resp.status_code
            encoding = resp.encoding or "utf-8"
            resp_headers = list(resp.headers.items())
        finally:
            await resp.aclose()

        decoded_text = bytes(raw_buf).decode(encoding, errors="replace")
        scrubbed_text = _scrub_secret_variants(decoded_text, target.secret_value)

        safe_headers: dict[str, str] = {}
        for key, value in resp_headers:
            if key.lower() in _STRIPPED_RESPONSE_HEADERS:
                continue
            safe_headers[key] = _scrub_secret_variants(value, target.secret_value)

        return {
            "status_code": status_code,
            "headers": safe_headers,
            "text": scrubbed_text,
            "truncated": truncated,
            "lease_calls_remaining": lease.max_calls - lease.calls_used,
        }

    async def aclose(self) -> None:
        """Close the underlying HTTP client if owned by this `CredentialRelay`."""
        if self._owns_client:
            await self._client.aclose()


__all__ = [
    "CredentialRelayError",
    "CredentialTarget",
    "CredentialLease",
    "CredentialRelay",
    "validate_outbound_url",
]
