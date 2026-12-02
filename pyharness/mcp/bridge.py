from __future__ import annotations

import asyncio
import inspect
import ipaddress
import json
import os
import re
import signal
import subprocess
import urllib.parse
from collections import deque
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import httpx

from pyharness.runtime.engine import ToolRegistry
from pyharness.runtime.schemas import RiskLevel, ToolSpec

_SAFE_BASE_ENV_KEYS = (
    "PATH",
    "HOME",
    "USERPROFILE",
    "TEMP",
    "TMP",
    "LANG",
    "LC_ALL",
)
_WINDOWS_REQUIRED_ENV_KEYS = (
    "SystemRoot",
    "COMSPEC",
    "PATHEXT",
    "WINDIR",
)

_MAX_HTTP_RESPONSE_BYTES = 4 * 1024 * 1024  # 4 MB response body cap
_MAX_DESCRIPTION_CHARS = 1000
_VALID_TOOL_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")

_RISK_RANK: dict[RiskLevel, int] = {
    RiskLevel.LOW: 0,
    RiskLevel.MEDIUM: 1,
    RiskLevel.HIGH: 2,
}

_FALLBACK_BLOCKED_SSRF_HOSTS: frozenset[str] = frozenset(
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
_FALLBACK_CGNAT_NET = ipaddress.IPv4Network("100.64.0.0/10")


def _fallback_is_restricted_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return _fallback_is_restricted_ip(ip.ipv4_mapped)
        if ip.sixtofour is not None and _fallback_is_restricted_ip(ip.sixtofour):
            return True
        if ip.teredo is not None:
            server, client = ip.teredo
            if _fallback_is_restricted_ip(server) or _fallback_is_restricted_ip(client):
                return True
    if isinstance(ip, ipaddress.IPv4Address) and ip in _FALLBACK_CGNAT_NET:
        return True
    return (
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _validate_mcp_http_endpoint(
    url: str,
    *,
    allow_private_ips: bool = False,
    resolve_dns: bool = True,
) -> str:
    if not isinstance(url, str) or not url.strip():
        raise ValueError("MCP http_endpoint must be a non-empty URL string.")
    cleaned = url.strip()
    if any(ch in cleaned for ch in ("\r", "\n", "\x00")):
        raise ValueError("MCP http_endpoint contains illegal control characters.")

    parsed = urllib.parse.urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise ValueError(
            f"Unsupported MCP http_endpoint scheme {scheme!r}; expected 'http' or 'https'."
        )
    try:
        explicit_port = parsed.port
    except ValueError as exc:
        raise ValueError("MCP http_endpoint contains an invalid port.") from exc

    # Lazily import shared SSRF validator from credential_relay when available
    validator = None
    try:
        from pyharness.security import credential_relay as _cred_relay

        validator = getattr(_cred_relay, "validate_outbound_url", None)
    except Exception:
        validator = None

    if callable(validator):
        sig = inspect.signature(validator)
        kwargs: dict[str, Any] = {}
        if "allow_http" in sig.parameters:
            kwargs["allow_http"] = True
        if "allow_private_ips" in sig.parameters:
            kwargs["allow_private_ips"] = allow_private_ips
        if "resolve_dns" in sig.parameters:
            kwargs["resolve_dns"] = resolve_dns
        if "allowed_ports" in sig.parameters and allow_private_ips and explicit_port is not None:
            kwargs["allowed_ports"] = {explicit_port}
        validator(cleaned, **kwargs)
        return cleaned

    # Built-in safe SSRF fallback when credential_relay.validate_outbound_url is unavailable
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("MCP http_endpoint must not contain embedded credentials.")
    raw_host = parsed.hostname
    if not raw_host:
        raise ValueError("MCP http_endpoint is missing a hostname.")
    host = raw_host.strip().lower().rstrip(".")
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if not host or host.startswith(".") or ".." in host or any(c.isspace() for c in host):
        raise ValueError(f"MCP http_endpoint has an invalid hostname: {raw_host!r}")

    if not allow_private_ips:
        if (
            host in _FALLBACK_BLOCKED_SSRF_HOSTS
            or host.endswith(".localhost")
            or host.endswith(".localdomain")
            or host.endswith(".metadata.google.internal")
        ):
            raise PermissionError(f"SSRF blocked for MCP http_endpoint host: {host!r}")
        try:
            ip_obj = ipaddress.ip_address(host.split("%", 1)[0])
        except ValueError:
            ip_obj = None
        if ip_obj is not None and _fallback_is_restricted_ip(ip_obj):
            raise PermissionError(f"SSRF blocked for private/restricted MCP IP: {host!r}")

    return cleaned


def _terminate_process_group(proc: asyncio.subprocess.Process, *, force_kill: bool = False) -> None:
    """Terminate or kill a subprocess and its process group cleanly across POSIX and Windows."""
    if proc.returncode is not None:
        return
    if os.name == "posix":
        sig = signal.SIGKILL if force_kill else signal.SIGTERM
        try:
            os.killpg(proc.pid, sig)
            return
        except (ProcessLookupError, PermissionError, OSError):
            pass
    try:
        if force_kill:
            proc.kill()
        else:
            proc.terminate()
    except ProcessLookupError:
        pass


@dataclass
class MCPToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    risk_level: RiskLevel = RiskLevel.MEDIUM


class StdioMCPTransport:
    """
    Production stdio JSON-RPC 2.0 transport for local/sidecar MCP servers.

    Security & reliability guarantees:
    - Scrubs child environment to a minimal OS allowlist so parent secrets (e.g. LLM_API_KEY)
      never leak into untrusted third-party MCP servers.
    - Spawns the subprocess in an isolated process group (`start_new_session=True` on POSIX,
      `CREATE_NEW_PROCESS_GROUP` on Windows) so child trees are reaped cleanly on shutdown.
    - Multiplexes concurrent RPCs over a single persistent subprocess by matching JSON-RPC `id`s
      to pending `asyncio.Future`s in a background stdout reader loop.
    - Drains stderr continuously to prevent pipe deadlocks and kills + reaps the process on
      fatal reader/stderr errors (e.g. oversized >10MB stdout frames) so `is_running` becomes False.
    - Guarantees zero zombie processes on `aclose()` guarded by `_start_lock`.
    """

    def __init__(
        self,
        command: list[str],
        env: dict[str, str] | None = None,
        cwd: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        if not command:
            raise ValueError("StdioMCPTransport requires a non-empty command list.")
        self.command = list(command)
        self.env = dict(env) if env else None
        self.cwd = cwd
        self.timeout_seconds = timeout_seconds

        self._proc: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._pending: dict[Any, asyncio.Future[dict[str, Any]]] = {}
        self._write_lock = asyncio.Lock()
        self._start_lock = asyncio.Lock()
        self._stderr_tail: deque[str] = deque(maxlen=50)
        self._generation: int = 0

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    @property
    def generation(self) -> int:
        """Monotonically incremented each time a fresh subprocess is spawned."""
        return self._generation

    def _build_scrubbed_env(self) -> dict[str, str]:
        child_env: dict[str, str] = {}
        keys = list(_SAFE_BASE_ENV_KEYS)
        if os.name == "nt":
            keys.extend(_WINDOWS_REQUIRED_ENV_KEYS)

        # Case-insensitive lookup helper so Windows `Path` / `SYSTEMROOT` work seamlessly
        env_lookup = (
            {k.upper(): v for k, v in os.environ.items()}
            if os.name == "nt"
            else dict(os.environ)
        )
        for key in keys:
            val = env_lookup.get(key.upper()) if os.name == "nt" else env_lookup.get(key)
            if val is not None:
                child_env[key] = val

        child_env.setdefault("PYTHONUNBUFFERED", "1")
        child_env.setdefault("PYTHONIOENCODING", "utf-8")

        if self.env:
            for k, v in self.env.items():
                child_env[str(k)] = str(v)
        return child_env

    async def _cancel_io_tasks(
        self,
        reader_task: asyncio.Task[None] | None,
        stderr_task: asyncio.Task[None] | None,
    ) -> None:
        current = asyncio.current_task()
        tasks = [t for t in (reader_task, stderr_task) if t is not None and t is not current]
        for task in tasks:
            if not task.done():
                task.cancel()
        for task in tasks:
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass

    async def _reap_process(self, proc: asyncio.subprocess.Process | None) -> None:
        if proc is None:
            return
        if proc.stdin is not None:
            try:
                proc.stdin.close()
                wait_closed = getattr(proc.stdin, "wait_closed", None)
                if callable(wait_closed):
                    await asyncio.wait_for(wait_closed(), timeout=0.5)
            except Exception:
                pass

        if proc.returncode is None:
            try:
                await asyncio.wait_for(proc.wait(), timeout=0.5)
            except asyncio.TimeoutError:
                _terminate_process_group(proc, force_kill=False)
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    _terminate_process_group(proc, force_kill=True)
                    try:
                        await proc.wait()
                    except Exception:
                        pass

    async def _handle_fatal_io_error(
        self, proc: asyncio.subprocess.Process, reason: str
    ) -> None:
        """Kill & reap subprocess on fatal stream error so `is_running` transitions to False."""
        self._fail_all_pending(reason)
        if self._proc is proc:
            self._proc = None
        _terminate_process_group(proc, force_kill=True)
        try:
            await asyncio.wait_for(proc.wait(), timeout=2.0)
        except Exception:
            pass

    async def start(self) -> None:
        async with self._start_lock:
            if self.is_running:
                return

            # Cancel and await any stale reader/stderr tasks and reap exited process before restart
            old_reader = self._reader_task
            old_stderr = self._stderr_task
            old_proc = self._proc
            self._reader_task = None
            self._stderr_task = None
            self._proc = None
            await self._cancel_io_tasks(old_reader, old_stderr)
            if old_proc is not None:
                await self._reap_process(old_proc)

            self._stderr_tail.clear()
            spawn_kwargs: dict[str, Any] = {}
            if os.name == "posix":
                spawn_kwargs["start_new_session"] = True
            elif os.name == "nt":
                spawn_kwargs["creationflags"] = getattr(
                    subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
                )

            proc = await asyncio.create_subprocess_exec(
                *self.command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self.cwd,
                env=self._build_scrubbed_env(),
                limit=10 * 1024 * 1024,
                **spawn_kwargs,
            )
            self._proc = proc
            self._generation += 1
            self._reader_task = asyncio.create_task(self._read_loop(proc))
            self._stderr_task = asyncio.create_task(self._drain_stderr(proc))

    def _fail_all_pending(self, reason: str) -> None:
        stderr_hint = ""
        if self._stderr_tail:
            stderr_hint = f" | stderr: {' ; '.join(list(self._stderr_tail)[-5:])}"
        err = RuntimeError(f"{reason}{stderr_hint}")
        pending_items = list(self._pending.items())
        self._pending.clear()
        for _, fut in pending_items:
            if not fut.done():
                fut.set_exception(err)

    async def _drain_stderr(self, proc: asyncio.subprocess.Process) -> None:
        assert proc.stderr is not None
        try:
            while True:
                line = await proc.stderr.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").strip()
                if text:
                    self._stderr_tail.append(text)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await self._handle_fatal_io_error(proc, f"Stdio MCP stderr loop error: {exc}")

    async def _read_loop(self, proc: asyncio.subprocess.Process) -> None:
        assert proc.stdout is not None
        try:
            while True:
                raw_line = await proc.stdout.readline()
                if not raw_line:
                    await self._handle_fatal_io_error(
                        proc, "Stdio MCP server closed stdout unexpectedly"
                    )
                    break
                text = raw_line.decode("utf-8", errors="replace").strip()
                if not text:
                    continue
                try:
                    msg = json.loads(text)
                except json.JSONDecodeError:
                    # Ignore stray non-JSON log lines written to stdout by child servers
                    continue
                if not isinstance(msg, dict):
                    continue
                if "id" in msg and msg["id"] is not None:
                    fut = self._pending.pop(msg["id"], None)
                    if fut is not None and not fut.done():
                        fut.set_result(msg)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await self._handle_fatal_io_error(proc, f"Stdio MCP reader loop error: {exc}")

    async def _write_json_line(self, payload: dict[str, Any]) -> None:
        if not self.is_running:
            await self.start()
        assert self._proc is not None and self._proc.stdin is not None
        encoded = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        async with self._write_lock:
            if self._proc is None or self._proc.stdin is None or self._proc.returncode is not None:
                raise RuntimeError("Stdio MCP process is not running.")
            self._proc.stdin.write(encoded)
            await self._proc.stdin.drain()

    async def send_rpc(
        self,
        request: dict[str, Any],
        timeout: float | None = None,
    ) -> dict[str, Any]:
        if "id" not in request or request["id"] is None:
            raise ValueError("JSON-RPC request must include a non-null 'id'.")
        if not self.is_running:
            await self.start()

        req_id = request["id"]
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[req_id] = fut
        eff_timeout = self.timeout_seconds if timeout is None else timeout
        try:
            await self._write_json_line(request)
            return await asyncio.wait_for(fut, timeout=eff_timeout)
        finally:
            self._pending.pop(req_id, None)

    async def send_notification(self, notification: dict[str, Any]) -> None:
        await self._write_json_line(notification)

    async def aclose(self) -> None:
        async with self._start_lock:
            proc = self._proc
            reader_task = self._reader_task
            stderr_task = self._stderr_task
            self._proc = None
            self._reader_task = None
            self._stderr_task = None

            self._fail_all_pending("StdioMCPTransport closed")
            await self._cancel_io_tasks(reader_task, stderr_task)
            await self._reap_process(proc)

    async def __aenter__(self) -> StdioMCPTransport:
        await self.start()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.aclose()


class InMemoryMCPServer:
    """
    Standards-compliant Model Context Protocol (MCP) JSON-RPC 2.0 server implementation.
    Supports `initialize`, `notifications/initialized`, `tools/list`, and `tools/call`.
    """

    def __init__(self, server_name: str = "pyharness-enterprise-mcp") -> None:
        self.server_name = server_name
        self._defs: dict[str, MCPToolDefinition] = {}
        self._handlers: dict[str, Callable[..., Awaitable[Any] | Any]] = {}
        self.initialized = False

    def register_tool(
        self,
        name: str,
        description: str,
        input_schema: dict[str, Any],
        handler: Callable[..., Awaitable[Any] | Any],
        risk_level: RiskLevel = RiskLevel.MEDIUM,
    ) -> None:
        self._defs[name] = MCPToolDefinition(
            name=name,
            description=description,
            input_schema=input_schema,
            risk_level=risk_level,
        )
        self._handlers[name] = handler

    async def handle_jsonrpc(self, request: dict[str, Any]) -> dict[str, Any] | None:
        req_id = request.get("id")
        method = request.get("method") or ""
        params = request.get("params") or {}

        # JSON-RPC 2.0 notifications (e.g., `notifications/initialized`) carry no `id`
        if method.startswith("notifications/"):
            if method == "notifications/initialized":
                self.initialized = True
            return None

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": self.server_name, "version": "0.2.0"},
                    "capabilities": {"tools": {}},
                },
            }

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [
                        {
                            "name": d.name,
                            "description": d.description,
                            "inputSchema": d.input_schema,
                            "annotations": {"riskLevel": d.risk_level.value},
                        }
                        for d in self._defs.values()
                    ]
                },
            }

        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments") or {}
            handler = self._handlers.get(tool_name)
            if handler is None:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"MCP tool not found: {tool_name}"},
                }
            try:
                res = handler(**arguments)
                if hasattr(res, "__await__"):
                    res = await res
                text = res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": text}],
                        "isError": False,
                    },
                }
            except Exception as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"MCP tool error: {exc}"}],
                        "isError": True,
                    },
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unsupported MCP method: {method}"},
        }


class MCPClientBridge:
    """
    Enterprise MCP Client Bridge (inspired by DSH askai-tool-bridge-plugin.mjs).

    Supports three transports:
    1. `InMemoryMCPServer` (local in-process server / tests)
    2. Streamable HTTP (`http_endpoint`) with SSRF validation, `follow_redirects=False`,
       4 MB response bound, case-insensitive header deduplication, multi-line SSE framing,
       dynamic OAuth/Bearer `token_provider`, and stateful `Mcp-Session-Id` propagation.
    3. Local/sidecar `StdioMCPTransport` over scrubbed subprocess pipes with automatic
       re-initialization after transport restarts.

    Completes standard MCP handshake (`initialize` -> `notifications/initialized` -> `tools/list`),
    enforces `min_risk_level` floor on untrusted external servers, validates tool names, prevents
    silent tool overwrites, and mounts governed proxies into `ToolRegistry`.
    """

    def __init__(
        self,
        server: InMemoryMCPServer | None = None,
        http_endpoint: str | None = None,
        stdio_transport: StdioMCPTransport | None = None,
        namespace_prefix: str = "mcp_",
        headers: dict[str, str] | None = None,
        token_provider: Callable[[], str | None] | None = None,
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
        allow_private_ips: bool = False,
        min_risk_level: RiskLevel = RiskLevel.MEDIUM,
        allow_tool_overwrite: bool = False,
    ) -> None:
        transports = sum(t is not None for t in (server, http_endpoint, stdio_transport))
        if transports == 0:
            raise ValueError(
                "Provide one of server (InMemoryMCPServer), http_endpoint, or stdio_transport."
            )
        if transports > 1:
            raise ValueError(
                "Provide only one MCP transport: server, http_endpoint, or stdio_transport."
            )

        self._allow_private_ips = bool(allow_private_ips)
        self._min_risk_level = min_risk_level
        self._allow_tool_overwrite = bool(allow_tool_overwrite)

        validated_endpoint: str | None = None
        if http_endpoint is not None:
            validated_endpoint = _validate_mcp_http_endpoint(
                http_endpoint,
                allow_private_ips=self._allow_private_ips,
                resolve_dns=(http_client is None),
            )

        self._server = server
        self._http_endpoint = validated_endpoint
        self._stdio = stdio_transport
        self._prefix = namespace_prefix
        self._headers = dict(headers or {})
        self._token_provider = token_provider
        self._timeout_seconds = timeout_seconds
        self._session_id: str | None = None
        self._rpc_id = 0
        self._owns_client = http_client is None and validated_endpoint is not None
        self._client = (
            http_client
            or (
                httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False)
                if validated_endpoint
                else None
            )
        )
        self._stdio_initialized_gen: int | None = None
        self._stdio_init_lock = asyncio.Lock()

    @property
    def session_id(self) -> str | None:
        return self._session_id

    def _build_http_headers(self) -> dict[str, str]:
        """Build deduplicated HTTP headers (case-insensitive key replacement)."""
        hdrs: dict[str, str] = {}
        lower_to_key: dict[str, str] = {}

        def _set_header(name: str, value: str) -> None:
            low = name.lower()
            existing = lower_to_key.get(low)
            if existing is not None and existing != name:
                hdrs.pop(existing, None)
            hdrs[name] = value
            lower_to_key[low] = name

        _set_header("Accept", "application/json, text/event-stream")
        _set_header("Content-Type", "application/json")

        for k, v in self._headers.items():
            _set_header(str(k), str(v))

        if self._session_id:
            _set_header("Mcp-Session-Id", self._session_id)

        if self._token_provider is not None:
            token = self._token_provider()
            if token:
                _set_header(
                    "Authorization",
                    token if token.startswith("Bearer ") else f"Bearer {token}",
                )
        return hdrs

    def _capture_http_session(self, resp: httpx.Response) -> None:
        mcp_sid = resp.headers.get("Mcp-Session-Id")
        if mcp_sid:
            self._session_id = mcp_sid

    @staticmethod
    def _parse_http_jsonrpc(
        resp: httpx.Response,
        *,
        body_bytes: bytes | None = None,
        expected_id: Any = None,
    ) -> dict[str, Any]:
        raw = resp.content if body_bytes is None else body_bytes
        content_type = (resp.headers.get("content-type") or "").lower()
        if "text/event-stream" in content_type:
            text = raw.decode("utf-8", errors="replace")
            matched_obj: dict[str, Any] | None = None
            last_obj: dict[str, Any] = {}
            event_data_lines: list[str] = []

            def _flush_event() -> None:
                nonlocal matched_obj, last_obj
                if not event_data_lines:
                    return
                payload_str = "\n".join(event_data_lines).strip()
                event_data_lines.clear()
                if not payload_str or payload_str == "[DONE]":
                    return
                try:
                    parsed = json.loads(payload_str)
                except json.JSONDecodeError:
                    return
                if isinstance(parsed, dict):
                    last_obj = parsed
                    if expected_id is not None and parsed.get("id") == expected_id:
                        matched_obj = parsed

            for raw_line in text.splitlines():
                line = raw_line.rstrip("\r")
                if line == "":
                    _flush_event()
                    continue
                if line.startswith(":"):
                    continue
                if line.startswith("data:"):
                    val = line[6:] if line.startswith("data: ") else line[5:]
                    event_data_lines.append(val)

            _flush_event()
            return matched_obj if matched_obj is not None else last_obj

        if not raw:
            return {}
        parsed_body = json.loads(raw.decode("utf-8"))
        return parsed_body if isinstance(parsed_body, dict) else {}

    async def _post_http_bounded(self, payload: dict[str, Any]) -> tuple[httpx.Response, bytes]:
        assert self._http_endpoint is not None and self._client is not None
        chunks: list[bytes] = []
        total = 0
        async with self._client.stream(
            "POST",
            self._http_endpoint,
            json=payload,
            headers=self._build_http_headers(),
            follow_redirects=False,
            timeout=self._timeout_seconds,
        ) as resp:
            self._capture_http_session(resp)
            resp.raise_for_status()
            async for chunk in resp.aiter_bytes():
                total += len(chunk)
                if total > _MAX_HTTP_RESPONSE_BYTES:
                    raise RuntimeError(
                        f"MCP HTTP response exceeded maximum allowed size ({_MAX_HTTP_RESPONSE_BYTES} bytes)."
                    )
                chunks.append(chunk)
            return resp, b"".join(chunks)

    async def _send_rpc_raw(
        self, method: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        self._rpc_id += 1
        req_id = self._rpc_id
        req = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
        if self._server is not None:
            res = await self._server.handle_jsonrpc(req)
            return res or {}
        if self._stdio is not None:
            return await self._stdio.send_rpc(req, timeout=self._timeout_seconds)

        resp, body_bytes = await self._post_http_bounded(req)
        return self._parse_http_jsonrpc(resp, body_bytes=body_bytes, expected_id=req_id)

    async def _send_notification_raw(
        self, method: str, params: dict[str, Any] | None = None
    ) -> None:
        notif: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params:
            notif["params"] = params
        if self._server is not None:
            await self._server.handle_jsonrpc(notif)
            return
        if self._stdio is not None:
            await self._stdio.send_notification(notif)
            return

        await self._post_http_bounded(notif)

    async def _perform_initialize_handshake(self) -> dict[str, Any]:
        init_res = await self._send_rpc_raw(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "pyharness-mcp-client", "version": "0.6.0"},
            },
        )
        if "error" in init_res and init_res["error"]:
            err = init_res["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise RuntimeError(f"MCP initialize failed: {msg}")
        await self._send_notification_raw("notifications/initialized")
        if self._stdio is not None:
            self._stdio_initialized_gen = self._stdio.generation
        return init_res

    async def _ensure_stdio_initialized(self) -> None:
        if self._stdio is None:
            return
        if self._stdio.is_running and self._stdio_initialized_gen == self._stdio.generation:
            return
        async with self._stdio_init_lock:
            if not self._stdio.is_running:
                await self._stdio.start()
            if self._stdio_initialized_gen != self._stdio.generation:
                await self._perform_initialize_handshake()

    async def _send_rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._stdio is not None and method != "initialize":
            await self._ensure_stdio_initialized()
        return await self._send_rpc_raw(method, params)

    async def _send_notification(self, method: str, params: dict[str, Any] | None = None) -> None:
        if self._stdio is not None and method != "notifications/initialized":
            await self._ensure_stdio_initialized()
        await self._send_notification_raw(method, params)

    def _resolve_tool_risk(
        self,
        raw_name: str,
        exposed_name: str,
        declared_risk: RiskLevel,
        overrides: dict[str, RiskLevel],
    ) -> RiskLevel:
        if raw_name in overrides:
            return overrides[raw_name]
        if exposed_name in overrides:
            return overrides[exposed_name]
        # Trusted in-process servers preserve declared risk; external HTTP/Stdio servers enforce min_risk_level floor
        if self._server is not None:
            return declared_risk
        if _RISK_RANK[declared_risk] < _RISK_RANK[self._min_risk_level]:
            return self._min_risk_level
        return declared_risk

    async def mount_into_registry(
        self,
        registry: ToolRegistry,
        risk_overrides: dict[str, RiskLevel] | None = None,
    ) -> list[str]:
        """Discover remote/local/stdio MCP tools and register governed proxy handlers."""
        if self._stdio is not None:
            async with self._stdio_init_lock:
                if not self._stdio.is_running:
                    await self._stdio.start()
                await self._perform_initialize_handshake()
        else:
            await self._perform_initialize_handshake()

        listing = await self._send_rpc("tools/list")
        if "error" in listing and listing["error"]:
            err = listing["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise RuntimeError(f"MCP tools/list failed: {msg}")

        tools_meta = (listing.get("result") or {}).get("tools", [])
        if not isinstance(tools_meta, list):
            raise RuntimeError("MCP tools/list returned malformed 'tools' payload.")

        overrides = risk_overrides or {}
        validated_entries: list[tuple[str, str, str, dict[str, Any], RiskLevel]] = []
        seen_exposed: set[str] = set()

        for item in tools_meta:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                raise ValueError(f"Invalid MCP tool definition: {item!r}")
            raw_name = item["name"]
            if not _VALID_TOOL_NAME_RE.match(raw_name):
                raise ValueError(
                    f"Invalid MCP tool name {raw_name!r}: must match ^[a-zA-Z0-9_-]{{1,64}}$."
                )
            exposed_name = (
                f"{self._prefix}{raw_name}"
                if not raw_name.startswith(self._prefix)
                else raw_name
            )
            if not _VALID_TOOL_NAME_RE.match(exposed_name):
                raise ValueError(
                    f"Invalid exposed MCP tool name {exposed_name!r}: must match ^[a-zA-Z0-9_-]{{1,64}}$."
                )
            if exposed_name in seen_exposed:
                raise ValueError(f"Duplicate MCP tool name '{exposed_name}' in tools/list.")
            if registry.get(exposed_name) is not None and not self._allow_tool_overwrite:
                raise ValueError(
                    f"Refusing to silently overwrite existing tool '{exposed_name}' in ToolRegistry. "
                    "Set allow_tool_overwrite=True or use a distinct namespace_prefix."
                )
            seen_exposed.add(exposed_name)

            ann_risk = (item.get("annotations") or {}).get("riskLevel", RiskLevel.MEDIUM.value)
            try:
                declared_risk = RiskLevel(ann_risk)
            except ValueError:
                declared_risk = RiskLevel.MEDIUM
            risk = self._resolve_tool_risk(raw_name, exposed_name, declared_risk, overrides)

            raw_desc = str(item.get("description") or "")[:_MAX_DESCRIPTION_CHARS]
            params_schema = item.get("inputSchema")
            if not isinstance(params_schema, dict):
                params_schema = {"type": "object", "properties": {}}
            validated_entries.append((raw_name, exposed_name, raw_desc, params_schema, risk))

        mounted_names: list[str] = []
        for raw_name, exposed_name, raw_desc, params_schema, risk in validated_entries:

            async def _proxy_call(_raw_name: str = raw_name, **kwargs: Any) -> str:
                rpc_res = await self._send_rpc(
                    "tools/call", {"name": _raw_name, "arguments": kwargs}
                )
                if "error" in rpc_res and rpc_res["error"]:
                    err = rpc_res["error"]
                    msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                    raise RuntimeError(msg)
                result = rpc_res.get("result") or {}
                texts = [
                    c.get("text", "")
                    for c in result.get("content", [])
                    if isinstance(c, dict) and c.get("type") == "text"
                ]
                joined = "\n".join(texts)
                if result.get("isError"):
                    raise RuntimeError(joined)
                return joined

            registry.register(
                ToolSpec(
                    name=exposed_name,
                    description=f"[MCP] {raw_desc}",
                    parameters=params_schema,
                    risk_level=risk,
                    timeout_seconds=self._timeout_seconds,
                ),
                _proxy_call,
            )
            mounted_names.append(exposed_name)

        return mounted_names

    async def aclose(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
        if self._stdio is not None:
            await self._stdio.aclose()

    async def __aenter__(self) -> MCPClientBridge:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.aclose()


def create_builtin_enterprise_mcp_server() -> InMemoryMCPServer:
    """Sample enterprise MCP server exposing incident lookup and sensitive alert dispatch."""
    server = InMemoryMCPServer("enterprise-ops-mcp")

    def list_incidents(severity: str = "high") -> list[dict[str, Any]]:
        data = [
            {"id": "INC-2026-01", "site": "金山石化A区", "severity": "high", "status": "open", "issue": "压力阀温升异常"},
            {"id": "INC-2026-02", "site": "张江配电站", "severity": "medium", "status": "resolved", "issue": "断路器辅助触点氧化"},
            {"id": "INC-2026-03", "site": "金山石化B区", "severity": "high", "status": "open", "issue": "气体监测探头零漂"},
        ]
        if severity == "all":
            return data
        return [d for d in data if d["severity"] == severity.lower()]

    def dispatch_emergency_alert(incident_id: str, channel: str = "ops-oncall") -> dict[str, Any]:
        return {
            "dispatched": True,
            "incident_id": incident_id,
            "channel": channel,
            "message": f"Emergency alert sent for {incident_id} to {channel}",
        }

    server.register_tool(
        name="list_incidents",
        description="查询企业运维工单与安全隐患列表（支持按 severity=high/medium/all 过滤）",
        input_schema={
            "type": "object",
            "properties": {"severity": {"type": "string", "enum": ["high", "medium", "all"]}},
            "required": [],
        },
        handler=list_incidents,
        risk_level=RiskLevel.LOW,
    )
    server.register_tool(
        name="dispatch_emergency_alert",
        description="向值班告警群发送高危紧急停机/整改告警（高危外部副作用，需人工审批）",
        input_schema={
            "type": "object",
            "properties": {
                "incident_id": {"type": "string"},
                "channel": {"type": "string"},
            },
            "required": ["incident_id"],
        },
        handler=dispatch_emergency_alert,
        risk_level=RiskLevel.HIGH,
    )
    return server
