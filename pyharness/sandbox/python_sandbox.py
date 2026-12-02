from __future__ import annotations

import ast
import asyncio
import concurrent.futures
import contextvars
import json
import threading
from collections import OrderedDict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pyharness.runtime.engine import ToolRegistry
from pyharness.runtime.interaction import current_turn_context
from pyharness.runtime.schemas import RiskLevel, ToolSpec
from pyharness.sandbox.providers import (
    SandboxProvider,
    SubprocessSandboxProvider,
)
from pyharness.security.auth import current_principal

_ALLOWED_IMPORTS = {"math", "statistics", "json", "datetime", "collections", "re", "csv"}
_FORBIDDEN_CALLS = {
    "eval",
    "exec",
    "compile",
    "open",
    "__import__",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
    "breakpoint",
    "input",
    "dir",
    "type",
}
_FORBIDDEN_IMPORT_NAMES = frozenset(
    {
        "sys",
        "os",
        "builtins",
        "importlib",
        "subprocess",
        "ctypes",
        "posix",
        "nt",
        "io",
        "signal",
        "gc",
        "inspect",
        "traceback",
        "codecs",
        "pickle",
        "marshal",
        "shutil",
        "pathlib",
        "socket",
        "urllib",
        "http",
        "operator",
        "types",
        "warnings",
        "threading",
        "multiprocessing",
    }
)
_REFLECTIVE_ATTRS = frozenset({"format", "format_map"}) | _FORBIDDEN_IMPORT_NAMES

_MAX_WORKSPACE_FILE_BYTES = 256 * 1024
_MAX_WORKSPACE_SESSION_BYTES = 512 * 1024
_DEFAULT_MAX_WORKSPACE_SESSIONS = 512


class SandboxSecurityError(ValueError):
    """Raised when Python code fails static AST security pre-flight audit."""


def _validate_workspace_filename(filename: str) -> str:
    if not isinstance(filename, str):
        raise ValueError("Workspace filename must be a string.")
    cleaned = filename.strip()
    if (
        not cleaned
        or cleaned in {".", ".."}
        or ".." in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or "\x00" in cleaned
        or len(cleaned) > 255
        or any(ord(ch) < 32 for ch in cleaned)
        or Path(cleaned).name != cleaned
    ):
        raise ValueError(
            f"Invalid workspace filename {filename!r}: must be a clean basename without path separators or '..'."
        )
    return cleaned


def _truncate_utf8(text: str, max_bytes: int) -> str:
    if max_bytes <= 0:
        return ""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def _workspace_key(session_id: str, tenant_id: str | None = None) -> str:
    sid = str(session_id or "").strip()
    if not sid:
        raise ValueError("session_id must be a non-empty string.")
    tid = str(tenant_id).strip() if tenant_id is not None else ""
    return f"{tid}::{sid}" if tid else sid


def _build_workspace_preamble(
    files: dict[str, str],
    *,
    max_file_bytes: int = _MAX_WORKSPACE_FILE_BYTES,
    max_session_bytes: int = _MAX_WORKSPACE_SESSION_BYTES,
) -> str:
    """
    Build a pure-literal Python preamble defining read-only `WORKSPACE_FILES`.
    Uses CPython's `str.__repr__` on validated `str` keys/values so zero dynamic
    execution, imports, or underscore attributes are introduced.
    """
    entries: list[str] = []
    remaining_bytes = max_session_bytes
    for raw_name, raw_content in files.items():
        clean_name = _validate_workspace_filename(raw_name)
        if not isinstance(raw_content, str):
            raise TypeError(f"Workspace file '{clean_name}' content must be a string.")
        allowed_bytes = min(max_file_bytes, remaining_bytes)
        if allowed_bytes <= 0 and raw_content:
            break
        bounded = _truncate_utf8(raw_content, allowed_bytes)
        remaining_bytes -= len(bounded.encode("utf-8"))
        key_lit = str.__repr__(f"{clean_name}")
        val_lit = str.__repr__(f"{bounded}")
        entries.append(f"{key_lit}: {val_lit}")
    return f"WORKSPACE_FILES = {{{', '.join(entries)}}}\n"


class PythonSandbox:
    """
    Governed Python Computation Sandbox backed by a pluggable `SandboxProvider` seam
    (`DockerSandboxProvider` | `E2BSandboxProvider` | `SubprocessSandboxProvider`).

    Defense-in-depth protections:
    1. Pre-flight `audit_ast` rejects non-whitelisted imports, wildcard/private/dangerous
       `ImportFrom` aliases (`from re import sys`, `from collections import *`), ALL private/dunder
       attributes (`attr.startswith("_")`), leaked module attributes (`.sys`, `.os`, etc.),
       and C-level string formatting reflection (`str.format` / `str.format_map`).
    2. Delegates execution out-of-process to `SandboxProvider` (ephemeral `--network=none`
       Docker container, Firecracker E2B MicroVM, or scrubbed-env isolated subprocess with
       read-only safe module namespaces) eliminating host GIL starvation, host secret leaks,
       and cross-thread stdout bleed.
    3. Supports thread-safe, LRU-bounded, optionally tenant-scoped read-only workspace file
       staging exposed as `WORKSPACE_FILES` (`dict[str, str]`).
    """

    def __init__(
        self,
        provider: SandboxProvider | None = None,
        timeout_seconds: float = 10.0,
        *,
        max_workspace_file_bytes: int = _MAX_WORKSPACE_FILE_BYTES,
        max_workspace_session_bytes: int = _MAX_WORKSPACE_SESSION_BYTES,
        max_sessions: int = _DEFAULT_MAX_WORKSPACE_SESSIONS,
    ) -> None:
        self.provider: SandboxProvider = provider or SubprocessSandboxProvider()
        self.timeout_seconds = timeout_seconds
        self.max_workspace_file_bytes = max_workspace_file_bytes
        self.max_workspace_session_bytes = max_workspace_session_bytes
        self.max_sessions = max(1, int(max_sessions))
        self._workspace_lock = threading.RLock()
        self._workspaces: OrderedDict[str, dict[str, str]] = OrderedDict()

    def set_workspace_file(
        self,
        session_id: str,
        filename: str,
        content: str,
        *,
        tenant_id: str | None = None,
    ) -> dict[str, Any]:
        """Stage a read-only text file into a session's bounded sandbox workspace."""
        key = _workspace_key(session_id, tenant_id=tenant_id)
        sid = str(session_id).strip()
        clean_name = _validate_workspace_filename(filename)
        if not isinstance(content, str):
            raise TypeError("Workspace file content must be a string.")

        with self._workspace_lock:
            existing = self._workspaces.get(key, {})
            other_bytes = sum(
                len(val.encode("utf-8")) for fname, val in existing.items() if fname != clean_name
            )
            remaining_bytes = self.max_workspace_session_bytes - other_bytes
            if remaining_bytes <= 0 and content:
                raise ValueError(
                    f"Session '{sid}' workspace capacity exceeded "
                    f"(max {self.max_workspace_session_bytes} bytes total)."
                )

            bounded = _truncate_utf8(content, min(self.max_workspace_file_bytes, remaining_bytes))
            if key not in self._workspaces:
                while len(self._workspaces) >= self.max_sessions:
                    self._workspaces.popitem(last=False)
                self._workspaces[key] = {}
            else:
                self._workspaces.move_to_end(key)
            self._workspaces[key][clean_name] = bounded

        res: dict[str, Any] = {
            "session_id": sid,
            "filename": clean_name,
            "char_count": len(bounded),
        }
        if tenant_id is not None:
            res["tenant_id"] = str(tenant_id).strip()
        return res

    def list_workspace_files(
        self,
        session_id: str,
        *,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """List staged read-only workspace files for `session_id`."""
        sid = str(session_id or "").strip()
        if not sid:
            return []
        key = _workspace_key(sid, tenant_id=tenant_id)
        with self._workspace_lock:
            files = self._workspaces.get(key)
            if files is None and tenant_id is not None:
                files = self._workspaces.get(sid)
            if not files:
                return []
            return [
                {"filename": name, "char_count": len(text)}
                for name, text in files.items()
            ]

    def clear_workspace(
        self,
        session_id: str,
        *,
        tenant_id: str | None = None,
    ) -> None:
        """Remove all staged workspace files for `session_id` (optionally scoped to `tenant_id`)."""
        sid = str(session_id or "").strip()
        if not sid:
            return
        with self._workspace_lock:
            if tenant_id is not None:
                self._workspaces.pop(_workspace_key(sid, tenant_id=tenant_id), None)
                return
            self._workspaces.pop(sid, None)
            suffix = f"::{sid}"
            for k in [k for k in self._workspaces if k.endswith(suffix)]:
                self._workspaces.pop(k, None)

    def evict_idle_sessions(self, active_session_ids: Iterable[str]) -> int:
        """Evict all staged workspaces whose session_id is not in `active_session_ids`."""
        active = {str(s).strip() for s in active_session_ids if str(s).strip()}
        evicted = 0
        with self._workspace_lock:
            for key in list(self._workspaces.keys()):
                sid = key.split("::", 1)[1] if "::" in key else key
                if sid not in active:
                    self._workspaces.pop(key, None)
                    evicted += 1
        return evicted

    @staticmethod
    def audit_ast(code: str) -> ast.Module:
        try:
            tree = ast.parse(code, mode="exec")
        except SyntaxError as exc:
            raise SyntaxError(f"Python syntax error at line {exc.lineno}: {exc.msg}") from exc

        for node in ast.walk(tree):
            # 1. Block non-whitelisted imports & dangerous/private import targets
            if isinstance(node, ast.Import):
                for alias in node.names:
                    parts = alias.name.split(".")
                    root = parts[0]
                    if root not in _ALLOWED_IMPORTS or any(
                        p.startswith("_") or p in _FORBIDDEN_IMPORT_NAMES for p in parts
                    ):
                        raise SandboxSecurityError(
                            f"Import of '{alias.name}' is forbidden in sandbox. Allowed: {sorted(_ALLOWED_IMPORTS)}"
                        )
                    if alias.asname and (
                        alias.asname.startswith("_") or alias.asname in _FORBIDDEN_CALLS
                    ):
                        raise SandboxSecurityError(
                            f"Import alias '{alias.asname}' is forbidden in sandbox."
                        )
            elif isinstance(node, ast.ImportFrom):
                if node.level != 0:
                    raise SandboxSecurityError("Relative imports are forbidden in sandbox.")
                mod = node.module or ""
                parts = mod.split(".")
                root = parts[0]
                if root not in _ALLOWED_IMPORTS or any(
                    p.startswith("_") or p in _FORBIDDEN_IMPORT_NAMES for p in parts
                ):
                    raise SandboxSecurityError(
                        f"Import from '{node.module}' is forbidden in sandbox."
                    )
                for alias in node.names:
                    if alias.name == "*":
                        raise SandboxSecurityError(
                            f"Wildcard import from '{node.module}' is forbidden in sandbox."
                        )
                    if (
                        alias.name.startswith("_")
                        or alias.name in _FORBIDDEN_IMPORT_NAMES
                        or alias.name in _FORBIDDEN_CALLS
                    ):
                        raise SandboxSecurityError(
                            f"Import of '{alias.name}' from '{node.module}' is forbidden in sandbox."
                        )
                    if alias.asname and (
                        alias.asname.startswith("_") or alias.asname in _FORBIDDEN_CALLS
                    ):
                        raise SandboxSecurityError(
                            f"Import alias '{alias.asname}' is forbidden in sandbox."
                        )
            # 2. Block ALL single/double underscore private & dunder attributes + str.format + leaked modules
            elif isinstance(node, ast.Attribute):
                if node.attr.startswith("_") or node.attr in _REFLECTIVE_ATTRS:
                    raise SandboxSecurityError(
                        f"Access to private/dunder or reflective attribute '{node.attr}' is forbidden for sandbox safety."
                    )
            # 3. Block forbidden builtin calls & underscore identifiers
            elif isinstance(node, ast.Name):
                if node.id.startswith("_") or node.id in _FORBIDDEN_CALLS:
                    raise SandboxSecurityError(f"Use of '{node.id}' is forbidden in sandbox.")
        return tree

    async def arun(
        self,
        code: str,
        *,
        workspace_files: dict[str, str] | None = None,
    ) -> str:
        # Layer 1: zero-latency host AST pre-check on raw user code BEFORE any preamble injection
        self.audit_ast(code)

        # Resolve read-only session workspace files (explicit override > active turn session)
        active_files: dict[str, str] | None = None
        if workspace_files is not None:
            active_files = dict(workspace_files)
        else:
            turn_ctx = current_turn_context.get()
            if turn_ctx is not None:
                principal = current_principal.get()
                with self._workspace_lock:
                    matched_key: str | None = None
                    if principal is not None:
                        scoped_key = _workspace_key(turn_ctx.session_id, tenant_id=principal.tenant_id)
                        if scoped_key in self._workspaces:
                            matched_key = scoped_key
                    else:
                        default_key = _workspace_key(turn_ctx.session_id, tenant_id="default")
                        if default_key in self._workspaces:
                            matched_key = default_key
                    if matched_key is None and turn_ctx.session_id in self._workspaces:
                        matched_key = turn_ctx.session_id
                    if matched_key is not None:
                        self._workspaces.move_to_end(matched_key)
                        active_files = dict(self._workspaces[matched_key])

        effective_code = code
        if active_files:
            preamble = _build_workspace_preamble(
                active_files,
                max_file_bytes=self.max_workspace_file_bytes,
                max_session_bytes=self.max_workspace_session_bytes,
            )
            effective_code = f"{preamble}{code}"

        # Layer 2: isolated process / Docker container / E2B MicroVM execution
        exec_res = await self.provider.execute(
            code=effective_code, timeout_seconds=self.timeout_seconds
        )
        payload = {
            "stdout": exec_res.stdout,
            "result": exec_res.result,
            "sandbox_provider": exec_res.provider,
        }
        return json.dumps(payload, ensure_ascii=False)

    def run(
        self,
        code: str,
        *,
        workspace_files: dict[str, str] | None = None,
    ) -> str:
        """Synchronous convenience wrapper preserving backward compatibility for callers/tests."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.arun(code, workspace_files=workspace_files))
        ctx = contextvars.copy_context()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(
                ctx.run,
                lambda: asyncio.run(self.arun(code, workspace_files=workspace_files)),
            ).result()

    async def aclose(self) -> None:
        await self.provider.aclose()

    def register_tools(self, registry: ToolRegistry) -> None:
        async def _run_python_sandbox_tool(code: str) -> str:
            return await self.arun(code)

        registry.register(
            ToolSpec(
                name="run_python_sandbox",
                description=(
                    "在进程/容器隔离且经 AST 安全审计的受限沙箱中执行纯数值/统计/CSV 解析 Python 代码"
                    "（支持 math/statistics/json/datetime/collections/re/csv，"
                    "若当前会话上传了文件，可通过只读字典 WORKSPACE_FILES[filename] 读取文本内容，"
                    "如 csv.reader(WORKSPACE_FILES['data.csv'].splitlines())；可赋值给 result 或 print 输出）"
                ),
                parameters={
                    "type": "object",
                    "properties": {"code": {"type": "string", "description": "待执行的 Python 代码"}},
                    "required": ["code"],
                },
                risk_level=RiskLevel.MEDIUM,
                timeout_seconds=self.timeout_seconds + 2.0,
            ),
            _run_python_sandbox_tool,
        )
