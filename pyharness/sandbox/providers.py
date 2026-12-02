from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import logging
import os
import struct
import sys
import urllib.parse
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_MAX_SANDBOX_OUTPUT_BYTES = 1_048_576  # 1 MB hard stdout/stderr cap

_BLOCKED_EXEC_HOSTS = frozenset(
    {"localhost", "metadata.google.internal", "169.254.169.254"}
)


class SandboxConfigurationError(RuntimeError):
    """Raised when an explicitly requested SandboxProvider is misconfigured or unreachable (fail-closed)."""


class SandboxTimeoutError(TimeoutError):
    """Raised when isolated sandbox execution exceeds its wall-clock budget."""


@dataclass
class SandboxExecutionResult:
    stdout: str
    result: Any
    provider: str


# Self-contained guest runner executed inside Docker Container, E2B MicroVM, or Isolated Subprocess.
# Performs second-layer AST verification inside the guest, wraps whitelisted modules into read-only
# safe namespaces (stripping all underscore & leaked module attributes), and captures stdout cleanly.
_GUEST_RUNNER_SCRIPT = r"""
import ast, base64, io, json, math, statistics, sys, types
from contextlib import redirect_stdout

_MAX_STDOUT_CHARS = 512 * 1024
_ALLOWED_IMPORTS = {"math", "statistics", "json", "datetime", "collections", "re", "csv"}
_FORBIDDEN_CALLS = {
    "eval", "exec", "compile", "open", "__import__", "getattr", "setattr",
    "delattr", "globals", "locals", "vars", "breakpoint", "input", "dir", "type",
}
_FORBIDDEN_IMPORT_NAMES = {
    "sys", "os", "builtins", "importlib", "subprocess", "ctypes", "posix", "nt",
    "io", "signal", "gc", "inspect", "traceback", "codecs", "pickle", "marshal",
    "shutil", "pathlib", "socket", "urllib", "http", "operator", "types",
    "warnings", "threading", "multiprocessing",
}
_REFLECTIVE_ATTRS = {"format", "format_map"} | _FORBIDDEN_IMPORT_NAMES
_SAFE_BUILTINS = {
    "abs": abs, "all": all, "any": any, "bool": bool, "dict": dict,
    "enumerate": enumerate, "filter": filter, "float": float, "int": int,
    "len": len, "list": list, "map": map, "max": max, "min": min, "pow": pow,
    "print": print, "range": range, "round": round, "set": set, "sorted": sorted,
    "str": str, "sum": sum, "tuple": tuple, "zip": zip,
}

class _ReadOnlyModuleProxy:
    __slots__ = ("_attrs",)
    def __init__(self, attrs):
        object.__setattr__(self, "_attrs", attrs)
    def __getattr__(self, item):
        attrs = object.__getattribute__(self, "_attrs")
        if item in attrs:
            return attrs[item]
        raise AttributeError(f"Sandbox module has no permitted attribute '{item}'")
    def __setattr__(self, item, value):
        raise PermissionError("Sandbox module namespaces are read-only")
    def __delattr__(self, item):
        raise PermissionError("Sandbox module namespaces are read-only")

def _wrap_module(mod):
    safe_attrs = {}
    for attr_name in dir(mod):
        if (
            attr_name.startswith("_")
            or attr_name in _FORBIDDEN_IMPORT_NAMES
            or attr_name in _FORBIDDEN_CALLS
        ):
            continue
        try:
            val = getattr(mod, attr_name)
        except Exception:
            continue
        if isinstance(val, types.ModuleType):
            continue
        safe_attrs[attr_name] = val
    return _ReadOnlyModuleProxy(safe_attrs)

def _audit(code: str):
    tree = ast.parse(code, mode="exec")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] not in _ALLOWED_IMPORTS or any(
                    p.startswith("_") or p in _FORBIDDEN_IMPORT_NAMES for p in parts
                ):
                    raise PermissionError(f"Forbidden import: {alias.name}")
                if alias.asname and (alias.asname.startswith("_") or alias.asname in _FORBIDDEN_CALLS):
                    raise PermissionError(f"Forbidden import alias: {alias.asname}")
        elif isinstance(node, ast.ImportFrom):
            if node.level != 0:
                raise PermissionError("Relative imports are forbidden")
            mod = node.module or ""
            parts = mod.split(".")
            if parts[0] not in _ALLOWED_IMPORTS or any(
                p.startswith("_") or p in _FORBIDDEN_IMPORT_NAMES for p in parts
            ):
                raise PermissionError(f"Forbidden import from: {node.module}")
            for alias in node.names:
                if alias.name == "*":
                    raise PermissionError(f"Wildcard import from '{node.module}' is forbidden")
                if (
                    alias.name.startswith("_")
                    or alias.name in _FORBIDDEN_IMPORT_NAMES
                    or alias.name in _FORBIDDEN_CALLS
                ):
                    raise PermissionError(f"Forbidden import target '{alias.name}' from '{node.module}'")
                if alias.asname and (alias.asname.startswith("_") or alias.asname in _FORBIDDEN_CALLS):
                    raise PermissionError(f"Forbidden import alias: {alias.asname}")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or node.attr in _REFLECTIVE_ATTRS:
                raise PermissionError(f"Forbidden attribute access: {node.attr}")
        elif isinstance(node, ast.Name):
            if node.id.startswith("_") or node.id in _FORBIDDEN_CALLS:
                raise PermissionError(f"Forbidden identifier: {node.id}")
    return tree

def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level != 0:
        raise PermissionError("Relative imports are forbidden")
    parts = name.split(".")
    if parts[0] not in _ALLOWED_IMPORTS or any(
        p.startswith("_") or p in _FORBIDDEN_IMPORT_NAMES for p in parts
    ):
        raise PermissionError(f"Forbidden import: {name}")
    if fromlist:
        for item in fromlist:
            if (
                not isinstance(item, str)
                or item == "*"
                or item.startswith("_")
                or item in _FORBIDDEN_IMPORT_NAMES
                or item in _FORBIDDEN_CALLS
            ):
                raise PermissionError(f"Forbidden import target '{item}' from '{name}'")
    mod = __import__(name, None, None, fromlist or (), 0)
    return _wrap_module(mod)

def main():
    raw_b64 = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read().strip()
    code = base64.b64decode(raw_b64.encode("ascii")).decode("utf-8")
    try:
        tree = _audit(code)
        safe_globals = {
            "__builtins__": {**_SAFE_BUILTINS, "__import__": _safe_import},
            "math": _wrap_module(math),
            "statistics": _wrap_module(statistics),
            "json": _wrap_module(json),
        }
        local_ns = {}
        buf = io.StringIO()
        with redirect_stdout(buf):
            exec(compile(tree, "<isolated_sandbox>", "exec"), safe_globals, local_ns)
        res = local_ns.get("result")
        if not isinstance(res, (int, float, str, list, dict, bool, type(None))):
            res = repr(res)
        stdout_text = buf.getvalue().strip()
        if len(stdout_text) > _MAX_STDOUT_CHARS:
            stdout_text = stdout_text[:_MAX_STDOUT_CHARS] + "...[truncated]"
        sys.stdout.write(json.dumps({"ok": True, "stdout": stdout_text, "result": res}, ensure_ascii=True))
    except Exception as exc:
        sys.stdout.write(json.dumps({"ok": False, "error_type": type(exc).__name__, "error": str(exc)}, ensure_ascii=True))

if __name__ == "__main__":
    main()
"""


def _is_restricted_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _is_restricted_ip(ip.ipv4_mapped)
    return False


def _normalize_docker_http_host(host: str) -> str:
    """Normalize Docker HTTP/HTTPS/TCP URL while preserving TLS (`https://` or `DOCKER_TLS_VERIFY`)."""
    cleaned = host.strip()
    if cleaned.startswith(("https://", "http://")):
        return cleaned.rstrip("/")
    if cleaned.startswith("tcp://"):
        tls_verify = os.getenv("DOCKER_TLS_VERIFY", "").strip().lower() in {"1", "true", "yes"}
        scheme = "https://" if tls_verify else "http://"
        return (scheme + cleaned.removeprefix("tcp://")).rstrip("/")
    return cleaned.rstrip("/")


def _docker_tls_client_kwargs(base_url: str) -> dict[str, Any]:
    """Attach optional DOCKER_CERT_PATH client cert/CA configuration when connecting over HTTPS."""
    if not base_url.startswith("https://"):
        return {}
    cert_dir_raw = os.getenv("DOCKER_CERT_PATH", "").strip()
    if not cert_dir_raw:
        return {}
    cert_dir = Path(cert_dir_raw)
    kwargs: dict[str, Any] = {}
    ca_file = cert_dir / "ca.pem"
    if ca_file.is_file():
        kwargs["verify"] = str(ca_file)
    cert_file = cert_dir / "cert.pem"
    key_file = cert_dir / "key.pem"
    if cert_file.is_file() and key_file.is_file():
        kwargs["cert"] = (str(cert_file), str(key_file))
    return kwargs


def _decode_docker_multiplexed_logs(raw: bytes) -> str:
    """Decode Docker Engine multiplexed stdout/stderr stream frames (8-byte header per frame)."""
    if not raw:
        return ""
    # If raw response is already plain JSON (e.g. TTY or proxy), return directly
    stripped = raw.strip()
    if stripped.startswith(b"{") and stripped.endswith(b"}"):
        return stripped.decode("utf-8", errors="replace")

    chunks: list[bytes] = []
    offset = 0
    n = len(raw)
    while offset + 8 <= n:
        stream_type = raw[offset]
        if stream_type not in (0, 1, 2):
            return raw.decode("utf-8", errors="replace").strip()
        frame_len = struct.unpack(">I", raw[offset + 4 : offset + 8])[0]
        offset += 8
        if offset + frame_len > n:
            chunks.append(raw[offset:])
            break
        if stream_type == 1:  # stdout
            chunks.append(raw[offset : offset + frame_len])
        offset += frame_len
    return b"".join(chunks).decode("utf-8", errors="replace").strip()


async def _read_stream_bounded(
    stream: asyncio.StreamReader | None,
    max_bytes: int,
    *,
    raise_on_exceed: bool = False,
) -> bytes:
    if stream is None:
        return b""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await stream.read(65536)
        if not chunk:
            break
        remaining = max_bytes - total
        if remaining > 0:
            chunks.append(chunk[:remaining])
        total += len(chunk)
        if total > max_bytes:
            if raise_on_exceed:
                raise RuntimeError(
                    f"Sandbox process output exceeded maximum limit ({max_bytes} bytes)."
                )
            # Drain remaining bytes without storing in RAM
            continue
    return b"".join(chunks)


async def _write_stdin_and_close(
    stdin: asyncio.StreamWriter | None,
    payload: bytes,
) -> None:
    if stdin is None:
        return
    try:
        if payload:
            stdin.write(payload)
            await stdin.drain()
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass
    finally:
        try:
            stdin.close()
            wait_closed = getattr(stdin, "wait_closed", None)
            if callable(wait_closed):
                await wait_closed()
        except Exception:
            pass


def _make_posix_rlimit_preexec(timeout_seconds: float):
    """Build a safe POSIX preexec_fn applying CPU, file-size=0, and core-dump=0 rlimits."""
    if os.name != "posix":
        return None
    try:
        import resource
    except ImportError:
        return None

    cpu_limit = max(1, int(timeout_seconds) + 2)

    def _apply_limits() -> None:
        def _safe_set(res_id: int, soft_target: int, hard_target: int) -> None:
            try:
                cur_soft, cur_hard = resource.getrlimit(res_id)
                if cur_hard != resource.RLIM_INFINITY:
                    hard_val = min(hard_target, cur_hard)
                else:
                    hard_val = hard_target
                soft_val = min(soft_target, hard_val)
                if cur_soft != resource.RLIM_INFINITY:
                    soft_val = min(soft_val, cur_soft)
                resource.setrlimit(res_id, (soft_val, hard_val))
            except (ValueError, OSError):
                pass

        _safe_set(resource.RLIMIT_CPU, cpu_limit, cpu_limit)
        _safe_set(resource.RLIMIT_FSIZE, 0, 0)
        _safe_set(resource.RLIMIT_CORE, 0, 0)

    return _apply_limits


class SandboxProvider(ABC):
    """
    Cordis-style Pluggable Sandbox Seam (`@deepseek-ai/dsh-sandbox-*` equivalent).
    Decouples the model-facing `run_python_sandbox` tool from the underlying isolation boundary.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    async def execute(self, code: str, timeout_seconds: float = 10.0) -> SandboxExecutionResult:
        raise NotImplementedError

    async def aclose(self) -> None:
        return None


class SubprocessSandboxProvider(SandboxProvider):
    """
    Hardened Out-of-Process Isolated Python Sandbox (for zero-Docker local dev & CI).

    Protections over legacy in-process `exec()`:
    - Runs in a separate OS process via `python -I -B` (isolated mode).
    - Passes base64 code payload over `stdin` (immune to `ARG_MAX` / Windows `WinError 206`).
    - Scrubs host environment variables (`LLM_API_KEY` etc. do NOT exist in child env).
    - Applies POSIX `resource.setrlimit` (CPU, FSIZE=0, CORE=0) where supported.
    - Bounds stdout/stderr collection to 1 MB to prevent host OOM.
    - Terminates runaway CPU/infinite loops immediately via kernel `proc.kill()`.
    """

    @property
    def provider_name(self) -> str:
        return "subprocess"

    @staticmethod
    def _minimal_clean_env() -> dict[str, str]:
        if os.name == "nt":
            # Windows CPython requires SystemRoot to initialize BCrypt RNG on startup; zero secrets passed.
            return {"SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"), "PATH": ""}
        return {"LC_ALL": "C.UTF-8", "PATH": ""}

    async def execute(self, code: str, timeout_seconds: float = 10.0) -> SandboxExecutionResult:
        b64_payload = base64.b64encode(code.encode("utf-8")).decode("ascii")
        extra_kwargs: dict[str, Any] = {}
        preexec = _make_posix_rlimit_preexec(timeout_seconds)
        if preexec is not None:
            extra_kwargs["preexec_fn"] = preexec

        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            "-B",
            "-c",
            _GUEST_RUNNER_SCRIPT,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=self._minimal_clean_env(),
            **extra_kwargs,
        )

        async def _communicate() -> tuple[bytes, bytes]:
            _, stdout_data, stderr_data = await asyncio.gather(
                _write_stdin_and_close(proc.stdin, b64_payload.encode("ascii")),
                _read_stream_bounded(
                    proc.stdout, _MAX_SANDBOX_OUTPUT_BYTES, raise_on_exceed=True
                ),
                _read_stream_bounded(
                    proc.stderr, _MAX_SANDBOX_OUTPUT_BYTES, raise_on_exceed=False
                ),
            )
            await proc.wait()
            return stdout_data, stderr_data

        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                _communicate(), timeout=timeout_seconds
            )
        except (asyncio.TimeoutError, asyncio.CancelledError, RuntimeError) as exc:
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
            if isinstance(exc, asyncio.TimeoutError):
                raise SandboxTimeoutError(
                    f"Subprocess sandbox timed out and was killed after {timeout_seconds}s"
                ) from exc
            raise

        raw_out = stdout_bytes.decode("utf-8", errors="replace").strip()
        if not raw_out:
            err_txt = stderr_bytes.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Sandbox child process failed (code={proc.returncode}): {err_txt}")

        parsed = json.loads(raw_out)
        if not parsed.get("ok"):
            raise RuntimeError(f"{parsed.get('error_type', 'SandboxError')}: {parsed.get('error')}")
        return SandboxExecutionResult(
            stdout=parsed.get("stdout", ""),
            result=parsed.get("result"),
            provider=self.provider_name,
        )


class DockerSandboxProvider(SandboxProvider):
    """
    Enterprise Ephemeral Container Sandbox via Docker Engine REST API (supports gVisor `runsc`).

    Security posture:
    - `NetworkDisabled=True` & `NetworkMode="none"`: blocks outbound internet AND loopback
      control-plane attacks (mitigating CVE-2026-82533 class vulnerabilities).
    - `ReadonlyRootfs=True` + `noexec,nosuid` `/tmp` tmpfs.
    - `CapDrop=["ALL"]`, `no-new-privileges:true`, unprivileged `65534:65534` (`nobody`).
    - Hard cgroups limits: `Memory=256MB`, `MemorySwap=256MB`, `NanoCpus=0.5`, `PidsLimit=32`.
    - Guaranteed `DELETE /containers/{id}?force=true` cleanup on completion, timeout, or cancel.
    - Preserves `https://` TLS Docker daemon connections and caps log ingestion to 1 MB.
    """

    def __init__(
        self,
        docker_host: str | None = None,
        image: str = "python:3.11-slim",
        runtime: str | None = None,
        memory_bytes: int = 256 * 1024 * 1024,
        nano_cpus: int = 500_000_000,
        pids_limit: int = 32,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.image = image
        self.runtime = (runtime or "").strip() or None
        self.memory_bytes = memory_bytes
        self.nano_cpus = nano_cpus
        self.pids_limit = pids_limit
        self._owns_client = http_client is None

        host = (docker_host or os.getenv("DOCKER_HOST") or "").strip()
        if http_client is not None:
            self._client = http_client
            self._base_url = "http://docker-engine"
        elif host.startswith(("tcp://", "http://", "https://")):
            self._base_url = _normalize_docker_http_host(host)
            tls_kwargs = _docker_tls_client_kwargs(self._base_url)
            self._client = httpx.AsyncClient(timeout=30.0, **tls_kwargs)
        else:
            uds_path = host.removeprefix("unix://") if host.startswith("unix://") else "/var/run/docker.sock"
            transport = httpx.AsyncHTTPTransport(uds=uds_path)
            self._base_url = "http://docker-engine"
            self._client = httpx.AsyncClient(transport=transport, timeout=30.0)

    @property
    def provider_name(self) -> str:
        return f"docker+{self.runtime}" if self.runtime else "docker"

    async def ping(self) -> bool:
        try:
            resp = await self._client.get(f"{self._base_url}/_ping", timeout=2.0)
            return resp.status_code == 200
        except Exception:
            return False

    async def execute(self, code: str, timeout_seconds: float = 10.0) -> SandboxExecutionResult:
        b64_payload = base64.b64encode(code.encode("utf-8")).decode("ascii")
        host_config: dict[str, Any] = {
            "NetworkMode": "none",
            "ReadonlyRootfs": True,
            "Tmpfs": {"/tmp": "rw,noexec,nosuid,size=64m"},
            "Memory": self.memory_bytes,
            "MemorySwap": self.memory_bytes,
            "NanoCpus": self.nano_cpus,
            "PidsLimit": self.pids_limit,
            "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges:true"],
        }
        if self.runtime:
            host_config["Runtime"] = self.runtime

        create_body = {
            "Image": self.image,
            "Cmd": ["python3", "-I", "-B", "-c", _GUEST_RUNNER_SCRIPT, b64_payload],
            "User": "65534:65534",
            "NetworkDisabled": True,
            "Env": [],
            "AttachStdout": True,
            "AttachStderr": True,
            "Tty": False,
            "HostConfig": host_config,
        }

        create_resp = await self._client.post(
            f"{self._base_url}/containers/create", json=create_body
        )
        create_resp.raise_for_status()
        container_id = create_resp.json()["Id"]

        try:
            start_resp = await self._client.post(f"{self._base_url}/containers/{container_id}/start")
            start_resp.raise_for_status()

            try:
                wait_resp = await asyncio.wait_for(
                    self._client.post(
                        f"{self._base_url}/containers/{container_id}/wait",
                        timeout=timeout_seconds + 2.0,
                    ),
                    timeout=timeout_seconds,
                )
                wait_resp.raise_for_status()
            except asyncio.TimeoutError as exc:
                raise SandboxTimeoutError(
                    f"Docker sandbox container exceeded {timeout_seconds}s and was force-destroyed"
                ) from exc

            raw_chunks: list[bytes] = []
            total_bytes = 0
            async with self._client.stream(
                "GET",
                f"{self._base_url}/containers/{container_id}/logs",
                params={"stdout": "true", "stderr": "true"},
            ) as logs_resp:
                logs_resp.raise_for_status()
                async for chunk in logs_resp.aiter_bytes():
                    total_bytes += len(chunk)
                    if total_bytes > _MAX_SANDBOX_OUTPUT_BYTES:
                        raise RuntimeError(
                            f"Docker sandbox logs exceeded maximum limit ({_MAX_SANDBOX_OUTPUT_BYTES} bytes)."
                        )
                    raw_chunks.append(chunk)

            decoded = _decode_docker_multiplexed_logs(b"".join(raw_chunks))
            if not decoded:
                raise RuntimeError("Docker sandbox produced empty output (possible OOM kill).")

            last_line = decoded.splitlines()[-1].strip()
            parsed = json.loads(last_line)
            if not parsed.get("ok"):
                raise RuntimeError(f"{parsed.get('error_type', 'SandboxError')}: {parsed.get('error')}")
            return SandboxExecutionResult(
                stdout=parsed.get("stdout", ""),
                result=parsed.get("result"),
                provider=self.provider_name,
            )
        finally:
            try:
                del_resp = await self._client.delete(
                    f"{self._base_url}/containers/{container_id}",
                    params={"force": "true", "v": "true"},
                )
                if del_resp.status_code >= 400 and del_resp.status_code != 404:
                    logger.warning(
                        "Failed to force-delete Docker sandbox container %s (HTTP %s).",
                        container_id,
                        del_resp.status_code,
                    )
            except Exception as exc:
                logger.warning(
                    "Failed to delete Docker sandbox container %s during cleanup: %s",
                    container_id,
                    exc,
                )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


class E2BSandboxProvider(SandboxProvider):
    """
    Remote Firecracker MicroVM Sandbox Provider via E2B REST & Execution API.

    Ideal for untrusted multi-tenant SaaS workloads requiring hardware-virtualized guest kernels.
    """

    def __init__(
        self,
        api_key: str,
        api_url: str = "https://api.e2b.dev",
        template_id: str = "code-interpreter-v1",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key.strip():
            raise SandboxConfigurationError("E2BSandboxProvider requires a non-empty E2B_API_KEY.")
        self.api_key = api_key.strip()
        self.api_url = api_url.rstrip("/")
        self.template_id = template_id
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(timeout=30.0, follow_redirects=False)

    @property
    def provider_name(self) -> str:
        return "e2b-microvm"

    def _validate_exec_url(self, exec_url: str) -> str:
        if not isinstance(exec_url, str) or not exec_url.strip():
            raise SandboxConfigurationError("E2B execUrl must be a non-empty URL string.")
        cleaned = exec_url.strip()
        parsed = urllib.parse.urlparse(cleaned)
        api_parsed = urllib.parse.urlparse(self.api_url)
        scheme = (parsed.scheme or "").lower()
        api_scheme = (api_parsed.scheme or "").lower()

        if parsed.username is not None or parsed.password is not None:
            raise SandboxConfigurationError("E2B execUrl must not contain embedded credentials.")
        try:
            _ = parsed.port
        except ValueError as exc:
            raise SandboxConfigurationError("E2B execUrl contains an invalid port.") from exc

        raw_host = parsed.hostname or ""
        host = raw_host.strip().lower().rstrip(".")
        if host.startswith("[") and host.endswith("]"):
            host = host[1:-1]
        if not host:
            raise SandboxConfigurationError("E2B execUrl is missing a hostname.")

        api_host = (api_parsed.hostname or "").strip().lower().rstrip(".")
        same_origin_as_api = scheme == api_scheme and parsed.netloc.lower() == api_parsed.netloc.lower()

        if scheme != "https" and not same_origin_as_api:
            raise SandboxConfigurationError(
                f"Disallowed E2B execUrl scheme {scheme!r}; expected 'https'."
            )

        if not same_origin_as_api and host != api_host:
            if (
                host in _BLOCKED_EXEC_HOSTS
                or host.endswith(".localhost")
                or host.endswith(".metadata.google.internal")
            ):
                raise SandboxConfigurationError(f"Blocked restricted E2B execUrl host: {host!r}")
            ip_candidate = host.split("%", 1)[0]
            try:
                parsed_ip = ipaddress.ip_address(ip_candidate)
            except ValueError:
                parsed_ip = None
            if parsed_ip is not None and _is_restricted_ip(parsed_ip):
                raise SandboxConfigurationError(
                    f"Blocked private/restricted E2B execUrl IP: {host!r}"
                )

        return cleaned

    async def execute(self, code: str, timeout_seconds: float = 10.0) -> SandboxExecutionResult:
        b64_payload = base64.b64encode(code.encode("utf-8")).decode("ascii")
        headers = {"X-API-Key": self.api_key, "Content-Type": "application/json"}

        create_resp = await self._client.post(
            f"{self.api_url}/sandboxes",
            headers=headers,
            json={"templateID": self.template_id, "timeout": max(30, int(timeout_seconds) + 15)},
        )
        create_resp.raise_for_status()
        sb_info = create_resp.json()
        sandbox_id = sb_info["sandboxID"]
        raw_exec_url = sb_info.get("execUrl") or f"{self.api_url}/sandboxes/{sandbox_id}/code/execution"
        exec_url = self._validate_exec_url(raw_exec_url)
        envd_token = (sb_info.get("envdAccessToken") or "").strip()

        try:
            # Never leak master X-API-Key to sandbox execution endpoint when envdAccessToken is present
            if envd_token:
                exec_headers = {
                    "Content-Type": "application/json",
                    "X-Access-Token": envd_token,
                }
            else:
                exec_headers = dict(headers)

            exec_resp = await asyncio.wait_for(
                self._client.post(
                    exec_url,
                    headers=exec_headers,
                    json={
                        "language": "python",
                        "cmd": ["python3", "-I", "-B", "-c", _GUEST_RUNNER_SCRIPT, b64_payload],
                    },
                    timeout=timeout_seconds + 2.0,
                ),
                timeout=timeout_seconds,
            )
            exec_resp.raise_for_status()
            body = exec_resp.json()

            if "stdout" in body and isinstance(body["stdout"], str) and body["stdout"].strip().startswith("{"):
                parsed = json.loads(body["stdout"].strip().splitlines()[-1])
                if not parsed.get("ok"):
                    raise RuntimeError(f"{parsed.get('error_type', 'SandboxError')}: {parsed.get('error')}")
                return SandboxExecutionResult(
                    stdout=parsed.get("stdout", ""),
                    result=parsed.get("result"),
                    provider=self.provider_name,
                )

            if body.get("error"):
                raise RuntimeError(f"E2B Execution Error: {body['error']}")
            return SandboxExecutionResult(
                stdout=str(body.get("stdout", "")).strip(),
                result=body.get("result"),
                provider=self.provider_name,
            )
        except asyncio.TimeoutError as exc:
            raise SandboxTimeoutError(
                f"E2B MicroVM execution timed out after {timeout_seconds}s"
            ) from exc
        finally:
            try:
                del_resp = await self._client.delete(
                    f"{self.api_url}/sandboxes/{sandbox_id}", headers=headers
                )
                if del_resp.status_code >= 400 and del_resp.status_code != 404:
                    logger.warning(
                        "Failed to destroy E2B sandbox %s (HTTP %s).",
                        sandbox_id,
                        del_resp.status_code,
                    )
            except Exception as exc:
                logger.warning("Failed to destroy E2B sandbox %s during cleanup: %s", sandbox_id, exc)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


def _is_docker_sandbox_ready(docker_host: str, image: str) -> bool:
    """
    Fast pre-flight probe used ONLY in `auto` mode: confirms the Docker daemon is
    reachable, accessible to the current user, and already has `image` cached locally.
    Explicit `docker` mode intentionally skips this fallback and fails closed.
    """
    encoded_image = urllib.parse.quote(image, safe="")
    try:
        if docker_host.startswith(("tcp://", "http://", "https://")):
            normalized = _normalize_docker_http_host(docker_host)
            tls_kwargs = _docker_tls_client_kwargs(normalized)
            with httpx.Client(timeout=0.5, **tls_kwargs) as client:
                resp = client.get(f"{normalized}/images/{encoded_image}/json")
                return resp.status_code == 200
        uds_path = (
            docker_host.removeprefix("unix://")
            if docker_host.startswith("unix://")
            else "/var/run/docker.sock"
        )
        if not Path(uds_path).exists():
            return False
        transport = httpx.HTTPTransport(uds=uds_path)
        with httpx.Client(transport=transport, timeout=0.5) as client:
            resp = client.get(f"http://docker-engine/images/{encoded_image}/json")
            return resp.status_code == 200
    except Exception:
        return False


def create_sandbox_provider(
    mode: str = "auto",
    *,
    docker_host: str | None = None,
    docker_image: str | None = None,
    docker_runtime: str | None = None,
    e2b_api_key: str | None = None,
    e2b_api_url: str | None = None,
) -> SandboxProvider:
    """
    Factory resolving the active SandboxProvider seam.
    - Explicit modes (`docker`, `e2b`) fail closed if required credentials/endpoints are missing.
    - `auto` selects `e2b` -> `docker` (when daemon & image are ready) -> `subprocess` in dev mode,
      or fails closed with `SandboxConfigurationError` when `HARNESS_AUTH_MODE=enforce`.
    """
    normalized = (mode or "auto").strip().lower()
    resolved_e2b_key = (e2b_api_key if e2b_api_key is not None else os.getenv("E2B_API_KEY", "")).strip()
    resolved_e2b_url = (e2b_api_url or os.getenv("E2B_API_URL") or "https://api.e2b.dev").strip()
    resolved_docker_host = (docker_host if docker_host is not None else os.getenv("DOCKER_HOST", "")).strip()
    resolved_image = (docker_image or os.getenv("DOCKER_SANDBOX_IMAGE") or "python:3.11-slim").strip()
    resolved_runtime = (docker_runtime if docker_runtime is not None else os.getenv("DOCKER_SANDBOX_RUNTIME", "")).strip() or None

    if normalized == "e2b":
        return E2BSandboxProvider(api_key=resolved_e2b_key, api_url=resolved_e2b_url)

    if normalized == "docker":
        if resolved_docker_host.startswith("unix://"):
            uds_candidate = resolved_docker_host.removeprefix("unix://")
            if not Path(uds_candidate).exists():
                raise SandboxConfigurationError(
                    f"HARNESS_SANDBOX_PROVIDER='docker' requested, but Docker socket '{uds_candidate}' does not exist (fail-closed)."
                )
        elif not resolved_docker_host and not Path("/var/run/docker.sock").exists():
            raise SandboxConfigurationError(
                "HARNESS_SANDBOX_PROVIDER='docker' requested, but neither DOCKER_HOST nor "
                "/var/run/docker.sock is available (fail-closed)."
            )
        return DockerSandboxProvider(
            docker_host=resolved_docker_host or None,
            image=resolved_image,
            runtime=resolved_runtime,
        )

    if normalized == "subprocess":
        return SubprocessSandboxProvider()

    if normalized == "auto":
        if resolved_e2b_key:
            return E2BSandboxProvider(api_key=resolved_e2b_key, api_url=resolved_e2b_url)
        if (resolved_docker_host or Path("/var/run/docker.sock").exists()) and _is_docker_sandbox_ready(
            resolved_docker_host, resolved_image
        ):
            return DockerSandboxProvider(
                docker_host=resolved_docker_host or None,
                image=resolved_image,
                runtime=resolved_runtime,
            )
        if os.getenv("HARNESS_AUTH_MODE", "").strip().lower() == "enforce":
            raise SandboxConfigurationError(
                "Fail-closed in HARNESS_AUTH_MODE='enforce': neither E2B nor Docker sandbox "
                "provider is ready. Configure E2B_API_KEY / Docker daemon, or explicitly opt in "
                "with HARNESS_SANDBOX_PROVIDER=subprocess."
            )
        return SubprocessSandboxProvider()

    raise SandboxConfigurationError(
        f"Unknown sandbox provider mode '{mode}'. Choose from: auto, docker, e2b, subprocess."
    )
