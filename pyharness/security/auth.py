from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import threading
import time
import uuid
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any, Iterator, Mapping

_DEV_DEFAULT_JWT_SECRET = "pyharness-dev-secret"
_MIN_PROD_JWT_SECRET_LEN = 32
_MAX_JWT_TTL_SECONDS = 7 * 86400
_MAX_PBKDF2_ITERATIONS = 2_000_000
_MAX_LOGIN_FAILURE_KEYS = 4096
_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class AuthenticationError(Exception):
    """Raised when incoming credentials are missing (in enforce mode), invalid, or expired."""


class AuthorizationError(Exception):
    """Raised when an authenticated principal lacks permissions for an operation."""


@dataclass(frozen=True)
class Principal:
    """Immutable authenticated caller identity propagated via ContextVar."""

    user_id: str
    tenant_id: str
    department: str = "default"
    roles: frozenset[str] = frozenset({"member"})
    daily_token_quota: int = 500_000
    daily_cost_limit_usd: float = 20.0
    auth_method: str = "anonymous"

    @property
    def is_admin(self) -> bool:
        return "admin" in self.roles

    def has_any_role(self, required: set[str] | frozenset[str] | list[str]) -> bool:
        return self.is_admin or bool(self.roles.intersection(required))

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "tenant_id": self.tenant_id,
            "department": self.department,
            "roles": sorted(self.roles),
            "daily_token_quota": self.daily_token_quota,
            "daily_cost_limit_usd": self.daily_cost_limit_usd,
            "auth_method": self.auth_method,
            "is_admin": self.is_admin,
        }


current_principal: ContextVar[Principal | None] = ContextVar(
    "pyharness_principal", default=None
)


@contextmanager
def use_principal(principal: Principal | None) -> Iterator[Principal | None]:
    """Bind `principal` to the current async/thread execution context and reset on exit."""
    token = current_principal.set(principal)
    try:
        yield principal
    finally:
        current_principal.reset(token)


def hash_password(
    password: str,
    salt: str | None = None,
    *,
    iterations: int = 120_000,
) -> str:
    """Hash a plaintext password using stdlib PBKDF2-HMAC-SHA256."""
    if not isinstance(password, str):
        raise TypeError("Password must be a string.")
    if isinstance(iterations, bool) or iterations <= 0 or iterations > _MAX_PBKDF2_ITERATIONS:
        raise ValueError(
            f"PBKDF2 iterations must be between 1 and {_MAX_PBKDF2_ITERATIONS}."
        )
    resolved_salt = secrets.token_hex(16) if salt is None else salt
    if "$" in resolved_salt:
        raise ValueError("PBKDF2 salt must not contain '$'.")
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        resolved_salt.encode("utf-8"),
        iterations,
    )
    return f"pbkdf2_sha256${iterations}${resolved_salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    if not isinstance(password, str) or not isinstance(stored_hash, str):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4:
        return False
    algorithm, raw_iterations, salt, expected = parts
    if algorithm != "pbkdf2_sha256" or not expected:
        return False
    try:
        iterations = int(raw_iterations)
    except ValueError:
        return False
    if iterations <= 0 or iterations > _MAX_PBKDF2_ITERATIONS:
        return False
    try:
        expected_bytes = expected.encode("ascii")
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        )
        actual = digest.hex()
        return hmac.compare_digest(actual.encode("ascii"), expected_bytes)
    except (ValueError, UnicodeEncodeError):
        return False


# Precomputed dummy PBKDF2 hash used on unknown/disabled usernames to equalize verification timing.
_DUMMY_PBKDF2_HASH: str = hash_password("pyharness-dummy-constant-time-sentinel")


@dataclass(frozen=True)
class UserAccount:
    """Immutable local password-authenticated user account."""

    username: str
    password_hash: str = field(repr=False)
    principal: Principal
    display_name: str = ""
    description: str = ""
    is_demo: bool = False
    demo_password: str | None = field(default=None, repr=False)


@lru_cache(maxsize=1)
def _default_demo_accounts() -> tuple[UserAccount, ...]:
    return (
        UserAccount(
            username="admin",
            password_hash=hash_password("admin123"),
            principal=Principal(
                user_id="admin",
                tenant_id="default",
                department="platform_security",
                roles=frozenset({"admin", "approver", "auditor", "member"}),
                auth_method="password",
            ),
            display_name="平台管理员 (Admin)",
            description="全租户管理员，拥有后台管理、审计与审批权限",
            is_demo=True,
            demo_password="admin123",
        ),
        UserAccount(
            username="supervisor",
            password_hash=hash_password("sup123"),
            principal=Principal(
                user_id="bob_supervisor",
                tenant_id="plant_a",
                department="ops_safety",
                roles=frozenset({"approver", "auditor", "member"}),
                auth_method="password",
            ),
            display_name="安全主管 (Supervisor)",
            description="plant_a 审批主管，可与 analyst 演示四眼原则(SoD)跨人审批",
            is_demo=True,
            demo_password="sup123",
        ),
        UserAccount(
            username="analyst",
            password_hash=hash_password("analyst123"),
            principal=Principal(
                user_id="alice_analyst",
                tenant_id="plant_a",
                department="data_ops",
                roles=frozenset({"member"}),
                auth_method="password",
            ),
            display_name="业务分析员 (Analyst)",
            description="plant_a 一线业务分析员，发起高危操作需主管审批",
            is_demo=True,
            demo_password="analyst123",
        ),
    )


def _reject_non_finite_json(value: str) -> Any:
    raise ValueError(f"Non-finite JSON constant not allowed in JWT: {value!r}")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    if not segment or not isinstance(segment, str):
        raise AuthenticationError("Malformed JWT segment.")
    if _B64URL_RE.fullmatch(segment) is None or (len(segment) % 4 == 1):
        raise AuthenticationError("Invalid base64url encoding in JWT.")
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(segment.encode("ascii") + padding.encode("ascii"))
    except (ValueError, UnicodeEncodeError, binascii.Error) as exc:
        raise AuthenticationError("Invalid base64url encoding in JWT.") from exc


def create_hs256_jwt(
    payload: dict[str, Any],
    secret: str,
    expires_in_seconds: int = 3600,
) -> str:
    """Create a compact HS256 JWT using Python stdlib only."""
    if not secret:
        raise ValueError("JWT secret must not be empty.")

    now = int(time.time())
    claims = dict(payload)
    claims.setdefault("iat", now)
    claims.setdefault("exp", now + int(expires_in_seconds))

    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = _b64url_encode(
        json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(
            claims,
            separators=(",", ":"),
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    sig_b64 = _b64url_encode(signature)
    return f"{header_b64}.{payload_b64}.{sig_b64}"


def verify_hs256_jwt(
    token: str,
    secret: str,
    issuer: str | None = None,
    audience: str | None = None,
) -> dict[str, Any]:
    """Verify an HS256 JWT signature, algorithm, expiration, and optional iss/aud claims."""
    if not token or not isinstance(token, str):
        raise AuthenticationError("Missing or invalid JWT token.")
    if not secret:
        raise AuthenticationError("JWT verification secret is not configured.")

    parts = token.strip().split(".")
    if len(parts) != 3:
        raise AuthenticationError("Malformed JWT: expected 3 dot-separated segments.")
    header_b64, payload_b64, sig_b64 = parts

    if (
        _B64URL_RE.fullmatch(header_b64) is None
        or _B64URL_RE.fullmatch(payload_b64) is None
        or _B64URL_RE.fullmatch(sig_b64) is None
    ):
        raise AuthenticationError("Invalid base64url encoding in JWT.")

    try:
        header = json.loads(
            _b64url_decode(header_b64).decode("utf-8"),
            parse_constant=_reject_non_finite_json,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise AuthenticationError("Malformed JWT header JSON.") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise AuthenticationError("Unsupported or invalid JWT algorithm; expected HS256.")

    try:
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    except UnicodeEncodeError as exc:
        raise AuthenticationError("Invalid non-ASCII characters in JWT.") from exc

    expected_sig = hmac.new(
        secret.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()
    actual_sig = _b64url_decode(sig_b64)
    if not hmac.compare_digest(actual_sig, expected_sig):
        raise AuthenticationError("Invalid JWT signature.")

    try:
        payload = json.loads(
            _b64url_decode(payload_b64).decode("utf-8"),
            parse_constant=_reject_non_finite_json,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise AuthenticationError("Malformed JWT payload JSON.") from exc

    if not isinstance(payload, dict):
        raise AuthenticationError("JWT payload must be a JSON object.")

    exp = payload.get("exp")
    if isinstance(exp, bool) or not isinstance(exp, (int, float)):
        raise AuthenticationError("JWT missing valid numeric 'exp' claim.")
    exp_float = float(exp)
    if not math.isfinite(exp_float):
        raise AuthenticationError("JWT 'exp' claim must be finite.")
    now = time.time()
    if now >= exp_float:
        raise AuthenticationError("JWT token has expired.")

    nbf = payload.get("nbf")
    if nbf is not None:
        if isinstance(nbf, bool) or not isinstance(nbf, (int, float)):
            raise AuthenticationError("JWT has invalid 'nbf' claim.")
        nbf_float = float(nbf)
        if not math.isfinite(nbf_float):
            raise AuthenticationError("JWT 'nbf' claim must be finite.")
        if now < nbf_float:
            raise AuthenticationError("JWT token is not yet valid.")

    if issuer is not None and payload.get("iss") != issuer:
        raise AuthenticationError("JWT issuer mismatch.")

    if audience is not None:
        aud = payload.get("aud")
        if isinstance(aud, str):
            aud_ok = aud == audience
        elif isinstance(aud, list):
            aud_ok = audience in aud
        else:
            aud_ok = False
        if not aud_ok:
            raise AuthenticationError("JWT audience mismatch.")

    return payload


def _parse_roles(raw: Any) -> frozenset[str]:
    if raw is None:
        return frozenset({"member"})
    if isinstance(raw, str):
        items = [part.strip() for part in raw.split(",") if part.strip()]
        return frozenset(items)
    if isinstance(raw, (list, set, frozenset, tuple)):
        items = [str(item).strip() for item in raw if str(item).strip()]
        return frozenset(items)
    return frozenset({"member"})


def _principal_from_claims(data: Mapping[str, Any], auth_method: str) -> Principal:
    user_id = str(data.get("user_id") or data.get("sub") or "").strip()
    if not user_id:
        raise AuthenticationError("Authenticated identity is missing 'sub'/'user_id'.")
    tenant_id = str(data.get("tenant_id") or "default").strip() or "default"
    department = str(data.get("department") or "default").strip() or "default"
    roles = _parse_roles(data.get("roles"))

    raw_token_quota = data.get("daily_token_quota", 500_000)
    raw_cost_limit = data.get("daily_cost_limit_usd", 20.0)
    if isinstance(raw_token_quota, bool) or isinstance(raw_cost_limit, bool):
        raise AuthenticationError("Invalid quota fields in principal claims.")
    try:
        if isinstance(raw_token_quota, float) and not math.isfinite(raw_token_quota):
            raise ValueError("Non-finite daily_token_quota")
        daily_token_quota = int(raw_token_quota)
        daily_cost_limit_usd = float(raw_cost_limit)
    except (TypeError, ValueError, OverflowError) as exc:
        raise AuthenticationError("Invalid quota fields in principal claims.") from exc

    if daily_token_quota <= 0:
        raise AuthenticationError("Claim 'daily_token_quota' must be positive.")
    if not math.isfinite(daily_cost_limit_usd) or daily_cost_limit_usd <= 0.0:
        raise AuthenticationError("Claim 'daily_cost_limit_usd' must be a positive finite number.")

    return Principal(
        user_id=user_id,
        tenant_id=tenant_id,
        department=department,
        roles=roles,
        daily_token_quota=daily_token_quota,
        daily_cost_limit_usd=daily_cost_limit_usd,
        auth_method=auth_method,
    )


class AuthManager:
    """
    Zero-external-dependency enterprise authentication gateway.

    Resolution priority:
    1. `Authorization: Bearer <HS256 JWT>` (with `jti` revocation checking)
    2. `X-API-Key: <key>`
    3. Trusted reverse-proxy headers (`X-Forwarded-User` + `X-Tenant-Id`) if explicitly enabled
       (with optional `X-Proxy-Signature` HMAC-SHA256 verification)
    4. `dev_anonymous` fallback (or `AuthenticationError` when `mode == "enforce"`)
    """

    def __init__(
        self,
        mode: str = "dev_anonymous",
        jwt_secret: str = _DEV_DEFAULT_JWT_SECRET,
        api_keys: dict[str, Principal] | None = None,
        trusted_proxy_headers: bool = False,
        jwt_issuer: str | None = None,
        jwt_audience: str | None = None,
        default_dev_principal: Principal | None = None,
        accounts: dict[str, UserAccount] | None = None,
        enable_demo_accounts: bool | None = None,
        *,
        proxy_hmac_secret: str | None = None,
        coordination: Any | None = None,
        max_login_failures: int = 10,
        login_lockout_window_seconds: float = 300.0,
    ) -> None:
        normalized_mode = mode.strip().lower()
        if normalized_mode not in {"dev_anonymous", "enforce"}:
            raise ValueError(
                f"Unsupported auth mode {mode!r}; expected 'dev_anonymous' or 'enforce'."
            )
        self.mode = normalized_mode

        if self.mode == "enforce":
            if (
                not isinstance(jwt_secret, str)
                or not jwt_secret.strip()
                or jwt_secret.strip() == _DEV_DEFAULT_JWT_SECRET
            ):
                raise ValueError(
                    "In 'enforce' mode, jwt_secret must be a non-empty secret distinct from "
                    f"the development default {_DEV_DEFAULT_JWT_SECRET!r}."
                )
            if enable_demo_accounts is True:
                raise ValueError(
                    "Demo accounts cannot be enabled when AuthManager mode is 'enforce'."
                )

        self._lock = threading.RLock()
        self.jwt_secret = jwt_secret
        self.api_keys: dict[str, Principal] = dict(api_keys or {})
        self.trusted_proxy_headers = bool(trusted_proxy_headers)
        self.proxy_hmac_secret: str | None = (
            proxy_hmac_secret.strip()
            if isinstance(proxy_hmac_secret, str) and proxy_hmac_secret.strip()
            else None
        )
        self.jwt_issuer = jwt_issuer or None
        self.jwt_audience = jwt_audience or None
        self._coordination = coordination
        self._max_login_failures = max(1, int(max_login_failures))
        self._login_lockout_window_seconds = max(1.0, float(login_lockout_window_seconds))
        self._login_failures: dict[str, deque[float]] = {}
        self._revoked_jtis: dict[str, float] = {}

        self.default_dev_principal = default_dev_principal or Principal(
            user_id="dev_operator",
            tenant_id="default",
            department="engineering",
            roles=frozenset({"member", "approver", "admin"}),
            auth_method="dev_anonymous",
        )
        self.accounts: dict[str, UserAccount] = {}
        if accounts:
            for key, account in accounts.items():
                normalized_key = key.strip().lower()
                if not normalized_key:
                    raise ValueError("Account username must not be empty.")
                self.accounts[normalized_key] = account

        if self.mode == "enforce":
            resolved_demo = False
        else:
            resolved_demo = (
                True if enable_demo_accounts is None else bool(enable_demo_accounts)
            )
        self.enable_demo_accounts = resolved_demo
        if resolved_demo:
            for demo_account in _default_demo_accounts():
                if demo_account.username not in self.accounts:
                    self.accounts[demo_account.username] = demo_account

    @classmethod
    def from_env(cls, *, coordination: Any | None = None) -> AuthManager:
        mode = os.getenv("HARNESS_AUTH_MODE", "dev_anonymous").strip() or "dev_anonymous"
        normalized_mode = mode.strip().lower()
        jwt_secret = os.getenv("HARNESS_JWT_SECRET", _DEV_DEFAULT_JWT_SECRET)
        if normalized_mode == "enforce":
            if not jwt_secret.strip() or jwt_secret.strip() == _DEV_DEFAULT_JWT_SECRET:
                raise ValueError(
                    "HARNESS_JWT_SECRET must be set to a strong, unique secret (>= 32 characters) "
                    "when HARNESS_AUTH_MODE=enforce; the development default is prohibited in production."
                )
            if len(jwt_secret) < _MIN_PROD_JWT_SECRET_LEN:
                raise ValueError(
                    f"HARNESS_JWT_SECRET must be at least {_MIN_PROD_JWT_SECRET_LEN} characters long "
                    "when HARNESS_AUTH_MODE=enforce. Generate a production secret with: "
                    "python -c \"import secrets; print(secrets.token_urlsafe(32))\""
                )

        jwt_issuer = os.getenv("HARNESS_JWT_ISSUER", "").strip() or None
        jwt_audience = os.getenv("HARNESS_JWT_AUDIENCE", "").strip() or None
        trusted_proxy = os.getenv("HARNESS_TRUST_PROXY_HEADERS", "").strip().lower() in {
            "true",
            "1",
            "yes",
        }
        proxy_hmac_secret = os.getenv("HARNESS_PROXY_HMAC_SECRET", "").strip() or None

        api_keys: dict[str, Principal] = {}
        raw_api_keys = os.getenv("HARNESS_API_KEYS_JSON", "").strip()
        if raw_api_keys:
            parsed = json.loads(raw_api_keys)
            if not isinstance(parsed, dict):
                raise ValueError("HARNESS_API_KEYS_JSON must be a JSON object mapping key -> principal.")
            for api_key, entry in parsed.items():
                if not isinstance(entry, Mapping):
                    raise ValueError(f"Invalid principal configuration for API key {api_key!r}.")
                api_keys[str(api_key)] = _principal_from_claims(entry, auth_method="api_key")

        return cls(
            mode=mode,
            jwt_secret=jwt_secret,
            api_keys=api_keys,
            trusted_proxy_headers=trusted_proxy,
            jwt_issuer=jwt_issuer,
            jwt_audience=jwt_audience,
            proxy_hmac_secret=proxy_hmac_secret,
            coordination=coordination,
        )

    def _lookup_api_key(self, candidate: str) -> Principal | None:
        candidate_bytes = candidate.encode("utf-8")
        matched: Principal | None = None
        with self._lock:
            items = list(self.api_keys.items())
        for stored_key, principal in items:
            if hmac.compare_digest(candidate_bytes, stored_key.encode("utf-8")):
                matched = principal
        return matched

    def _prune_revoked_jtis_locked(self, now: float) -> None:
        expired = [k for k, exp in self._revoked_jtis.items() if exp <= now]
        for k in expired:
            self._revoked_jtis.pop(k, None)

    def _extract_jti_and_ttl(
        self, token_or_jti: str, ttl_seconds: int | None
    ) -> tuple[str, int]:
        if not isinstance(token_or_jti, str) or not token_or_jti.strip():
            raise ValueError("token_or_jti must be a non-empty string.")
        raw = token_or_jti.strip()
        now = time.time()
        default_ttl = _MAX_JWT_TTL_SECONDS if ttl_seconds is None else max(1, int(ttl_seconds))

        if raw.count(".") == 2:
            parts = raw.split(".")
            header_b64, payload_b64, sig_b64 = parts
            if (
                _B64URL_RE.fullmatch(header_b64) is not None
                and _B64URL_RE.fullmatch(payload_b64) is not None
                and _B64URL_RE.fullmatch(sig_b64) is not None
            ):
                signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
                expected_sig = hmac.new(
                    self.jwt_secret.encode("utf-8"), signing_input, hashlib.sha256
                ).digest()
                actual_sig = _b64url_decode(sig_b64)
                if not hmac.compare_digest(actual_sig, expected_sig):
                    raise AuthenticationError("Invalid JWT signature.")
                try:
                    payload = json.loads(
                        _b64url_decode(payload_b64).decode("utf-8"),
                        parse_constant=_reject_non_finite_json,
                    )
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    raise AuthenticationError("Malformed JWT payload JSON.") from exc
                if not isinstance(payload, dict):
                    raise AuthenticationError("JWT payload must be a JSON object.")
                jti = str(payload.get("jti") or "").strip()
                if not jti:
                    raise ValueError("JWT does not contain a 'jti' claim to revoke.")
                if ttl_seconds is not None:
                    eff_ttl = max(1, int(ttl_seconds))
                else:
                    exp = payload.get("exp")
                    if isinstance(exp, (int, float)) and not isinstance(exp, bool) and math.isfinite(float(exp)):
                        eff_ttl = max(1, int(math.ceil(float(exp) - now)))
                    else:
                        eff_ttl = _MAX_JWT_TTL_SECONDS
                return jti, eff_ttl

        return raw, default_ttl

    def revoke_token(
        self,
        token_or_jti: str,
        *,
        ttl_seconds: int | None = None,
    ) -> str:
        """Revoke a JWT (by full token or `jti` claim) in memory and propagate to coordination if set."""
        jti, eff_ttl = self._extract_jti_and_ttl(token_or_jti, ttl_seconds)
        now = time.time()
        with self._lock:
            self._prune_revoked_jtis_locked(now)
            self._revoked_jtis[jti] = now + eff_ttl

        if self._coordination is not None and hasattr(self._coordination, "revoke_jti"):
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._coordination.revoke_jti(jti, ttl_seconds=eff_ttl))
            except RuntimeError:
                pass
        return jti

    async def arevoke_token(
        self,
        token_or_jti: str,
        *,
        ttl_seconds: int | None = None,
    ) -> str:
        """Async variant of `revoke_token` that awaits distributed coordination revocation."""
        jti, eff_ttl = self._extract_jti_and_ttl(token_or_jti, ttl_seconds)
        now = time.time()
        with self._lock:
            self._prune_revoked_jtis_locked(now)
            self._revoked_jtis[jti] = now + eff_ttl

        if self._coordination is not None and hasattr(self._coordination, "revoke_jti"):
            await self._coordination.revoke_jti(jti, ttl_seconds=eff_ttl)
        return jti

    def is_revoked(self, jti: str) -> bool:
        """Check whether a JWT `jti` has been revoked in the local or synchronous coordination store."""
        if not jti or not isinstance(jti, str):
            return False
        now = time.time()
        with self._lock:
            exp = self._revoked_jtis.get(jti)
            if exp is not None:
                if exp > now:
                    return True
                self._revoked_jtis.pop(jti, None)
        if self._coordination is not None and hasattr(self._coordination, "is_jti_revoked_sync"):
            return bool(self._coordination.is_jti_revoked_sync(jti))
        return False

    async def ais_revoked(self, jti: str) -> bool:
        """Async revocation check consulting both local cache and distributed `CoordinationBackend`."""
        if not jti or not isinstance(jti, str):
            return False
        if self.is_revoked(jti):
            return True
        if self._coordination is not None and hasattr(self._coordination, "is_jti_revoked"):
            return bool(await self._coordination.is_jti_revoked(jti))
        return False

    def _authenticate_non_jwt(self, lowered: Mapping[str, str]) -> Principal:
        # Priority 2: X-API-Key
        if "x-api-key" in lowered:
            api_key = lowered["x-api-key"].strip()
            principal = self._lookup_api_key(api_key) if api_key else None
            if principal is None:
                raise AuthenticationError("Invalid API key.")
            if principal.auth_method == "anonymous":
                return replace(principal, auth_method="api_key")
            return principal

        # Priority 3: Trusted reverse-proxy headers (opt-in only)
        if self.trusted_proxy_headers:
            forwarded_user = lowered.get("x-forwarded-user", "").strip()
            forwarded_tenant = lowered.get("x-tenant-id", "").strip()
            if forwarded_user:
                raw_roles = lowered.get("x-user-roles")
                raw_dept = lowered.get("x-department", "").strip()
                if self.proxy_hmac_secret is not None:
                    provided_sig = lowered.get("x-proxy-signature", "").strip()
                    if provided_sig.lower().startswith("sha256="):
                        provided_sig = provided_sig[7:].strip()
                    if not provided_sig:
                        raise AuthenticationError(
                            "Missing X-Proxy-Signature header for trusted proxy authentication."
                        )
                    canonical = (
                        f"{forwarded_user}|{forwarded_tenant}|{raw_roles or ''}|{raw_dept}"
                    )
                    expected_sig = hmac.new(
                        self.proxy_hmac_secret.encode("utf-8"),
                        canonical.encode("utf-8"),
                        hashlib.sha256,
                    ).hexdigest()
                    if not hmac.compare_digest(provided_sig.lower(), expected_sig.lower()):
                        raise AuthenticationError(
                            "Invalid X-Proxy-Signature for trusted proxy headers."
                        )
                roles = _parse_roles(raw_roles)
                department = raw_dept or "default"
                return Principal(
                    user_id=forwarded_user,
                    tenant_id=forwarded_tenant or "default",
                    department=department,
                    roles=roles,
                    auth_method="trusted_proxy",
                )

        # Fallback
        if self.mode == "enforce":
            raise AuthenticationError(
                "Authentication required: provide Authorization Bearer JWT or X-API-Key."
            )
        return self.default_dev_principal

    def authenticate(self, headers: Mapping[str, str]) -> Principal:
        lowered = {str(k).lower(): str(v) for k, v in headers.items()}

        # Priority 1: Authorization: Bearer <HS256 JWT>
        auth_header = lowered.get("authorization", "").strip()
        if auth_header:
            parts = auth_header.split(None, 1)
            if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
                raise AuthenticationError(
                    "Invalid Authorization header; expected 'Bearer <token>'."
                )
            claims = verify_hs256_jwt(
                parts[1].strip(),
                self.jwt_secret,
                issuer=self.jwt_issuer,
                audience=self.jwt_audience,
            )
            jti = claims.get("jti")
            if isinstance(jti, str) and jti and self.is_revoked(jti):
                raise AuthenticationError("Token has been revoked.")
            return _principal_from_claims(claims, auth_method="jwt")

        return self._authenticate_non_jwt(lowered)

    async def aauthenticate(self, headers: Mapping[str, str]) -> Principal:
        """Async authentication supporting distributed Redis `jti` revocation checks."""
        lowered = {str(k).lower(): str(v) for k, v in headers.items()}

        auth_header = lowered.get("authorization", "").strip()
        if auth_header:
            parts = auth_header.split(None, 1)
            if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
                raise AuthenticationError(
                    "Invalid Authorization header; expected 'Bearer <token>'."
                )
            claims = verify_hs256_jwt(
                parts[1].strip(),
                self.jwt_secret,
                issuer=self.jwt_issuer,
                audience=self.jwt_audience,
            )
            jti = claims.get("jti")
            if isinstance(jti, str) and jti and await self.ais_revoked(jti):
                raise AuthenticationError("Token has been revoked.")
            return _principal_from_claims(claims, auth_method="jwt")

        return self._authenticate_non_jwt(lowered)

    def register_account(
        self,
        username: str,
        password: str,
        principal: Principal,
        *,
        display_name: str = "",
        description: str = "",
    ) -> UserAccount:
        """Register or update a local password-authenticated account."""
        normalized = username.strip().lower()
        if not normalized:
            raise ValueError("Username must not be empty.")
        if not password:
            raise ValueError("Password must not be empty.")
        account = UserAccount(
            username=normalized,
            password_hash=hash_password(password),
            principal=principal,
            display_name=display_name,
            description=description,
            is_demo=False,
            demo_password=None,
        )
        with self._lock:
            self.accounts[normalized] = account
        return account

    def _prune_login_failures_locked(self, normalized: str, now: float) -> deque[float] | None:
        cutoff = now - self._login_lockout_window_seconds
        bucket = self._login_failures.get(normalized)
        if bucket is not None:
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                self._login_failures.pop(normalized, None)
                bucket = None
        if len(self._login_failures) > _MAX_LOGIN_FAILURE_KEYS:
            for k in list(self._login_failures.keys()):
                q = self._login_failures[k]
                while q and q[0] <= cutoff:
                    q.popleft()
                if not q:
                    self._login_failures.pop(k, None)
            while len(self._login_failures) > _MAX_LOGIN_FAILURE_KEYS:
                oldest_key = next(iter(self._login_failures))
                self._login_failures.pop(oldest_key, None)
        return bucket

    def _record_login_failure_locked(self, normalized: str, now: float) -> None:
        if not normalized:
            return
        bucket = self._prune_login_failures_locked(normalized, now)
        if bucket is None:
            bucket = deque()
            self._login_failures[normalized] = bucket
        bucket.append(now)

    def reset_login_failures(self, username: str | None = None) -> None:
        """Clear recorded password login failure history (all users or a single username)."""
        with self._lock:
            if username is None:
                self._login_failures.clear()
            else:
                self._login_failures.pop(username.strip().lower(), None)

    def authenticate_password(self, username: str, password: str) -> Principal:
        """Authenticate a local account with constant-time dummy hashing and lockout protection."""
        normalized = username.strip().lower() if isinstance(username, str) else ""
        now = time.monotonic()

        with self._lock:
            failures = self._prune_login_failures_locked(normalized, now)
            if failures is not None and len(failures) >= self._max_login_failures:
                raise AuthenticationError(
                    "Too many failed login attempts. Account temporarily locked; please try again later."
                )
            acct = self.accounts.get(normalized)

        is_disabled = acct is not None and not getattr(acct, "enabled", True)
        if acct is None or is_disabled:
            # Constant-time defense against username enumeration via PBKDF2 timing oracle.
            verify_password(password if isinstance(password, str) else "", _DUMMY_PBKDF2_HASH)
            with self._lock:
                self._record_login_failure_locked(normalized, time.monotonic())
            raise AuthenticationError("Invalid username or password.")

        if not isinstance(password, str) or not verify_password(password, acct.password_hash):
            if not isinstance(password, str):
                verify_password("", _DUMMY_PBKDF2_HASH)
            with self._lock:
                self._record_login_failure_locked(normalized, time.monotonic())
            raise AuthenticationError("Invalid username or password.")

        with self._lock:
            self._login_failures.pop(normalized, None)
        return replace(acct.principal, auth_method="password")

    def list_demo_accounts(self) -> list[dict[str, Any]]:
        """Return quick-switch summaries for built-in demo accounts in dev_anonymous mode only."""
        if self.mode != "dev_anonymous":
            return []
        with self._lock:
            accts = list(self.accounts.values())
        summaries: list[dict[str, Any]] = []
        for acct in accts:
            if not acct.is_demo:
                continue
            summaries.append(
                {
                    "username": acct.username,
                    "password": acct.demo_password,
                    "display_name": acct.display_name,
                    "description": acct.description,
                    "user_id": acct.principal.user_id,
                    "tenant_id": acct.principal.tenant_id,
                    "department": acct.principal.department,
                    "roles": sorted(acct.principal.roles),
                }
            )
        return summaries

    def issue_token(
        self,
        principal: Principal,
        expires_in_seconds: int = 3600,
    ) -> str:
        """Issue an HS256 JWT representing `principal` with unique `jti` and bounded TTL."""
        if isinstance(expires_in_seconds, bool) or not isinstance(expires_in_seconds, int):
            raise ValueError("expires_in_seconds must be an integer.")
        if expires_in_seconds < 1 or expires_in_seconds > _MAX_JWT_TTL_SECONDS:
            raise ValueError(
                f"expires_in_seconds must be between 1 and {_MAX_JWT_TTL_SECONDS} seconds (7 days)."
            )
        claims: dict[str, Any] = {
            "jti": uuid.uuid4().hex,
            "sub": principal.user_id,
            "user_id": principal.user_id,
            "tenant_id": principal.tenant_id,
            "department": principal.department,
            "roles": sorted(principal.roles),
            "daily_token_quota": principal.daily_token_quota,
            "daily_cost_limit_usd": principal.daily_cost_limit_usd,
        }
        if self.jwt_issuer is not None:
            claims["iss"] = self.jwt_issuer
        if self.jwt_audience is not None:
            claims["aud"] = self.jwt_audience
        return create_hs256_jwt(
            claims,
            self.jwt_secret,
            expires_in_seconds=expires_in_seconds,
        )
