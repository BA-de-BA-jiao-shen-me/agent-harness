from __future__ import annotations

import ast
import asyncio
import concurrent.futures
import contextvars
import json
from pathlib import Path
from typing import Any

from pyharness.runtime.engine import ToolRegistry
from pyharness.runtime.interaction import current_turn_context
from pyharness.runtime.schemas import RiskLevel, ToolSpec
from pyharness.sandbox.providers import (
    SandboxProvider,
    SubprocessSandboxProvider,
)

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
_REFLECTIVE_ATTRS = {"format", "format_map"}

_MAX_WORKSPACE_FILE_BYTES = 256 * 1024
_MAX_WORKSPACE_SESSION_BYTES = 512 * 1024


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
    1. Pre-flight `audit_ast` rejects non-whitelisted imports, ALL private/dunder attributes
       (`attr.startswith("_")` — closing `collections._sys` & `__subclasses__` chains),
       and C-level string formatting reflection (`str.format` / `str.format_map`).
    2. Delegates execution out-of-process to `SandboxProvider` (ephemeral `--network=none`
       Docker container, Firecracker E2B MicroVM, or scrubbed-env isolated subprocess)
       eliminating host GIL starvation, host secret leaks, and cross-thread stdout bleed.
    3. Supports session-scoped read-only workspace file staging exposed as `WORKSPACE_FILES`
       (`dict[str, str]`), strictly size-bounded and basename-validated.
    """

    def __init__(
        self,
        provider: SandboxProvider | None = None,
        timeout_seconds: float = 10.0,
        *,
        max_workspace_file_bytes: int = _MAX_WORKSPACE_FILE_BYTES,
        max_workspace_session_bytes: int = _MAX_WORKSPACE_SESSION_BYTES,
    ) -> None:
        self.provider: SandboxProvider = provider or SubprocessSandboxProvider()
        self.timeout_seconds = timeout_seconds
        self.max_workspace_file_bytes = max_workspace_file_bytes
        self.max_workspace_session_bytes = max_workspace_session_bytes
        self._workspaces: dict[str, dict[str, str]] = {}

    def set_workspace_file(self, session_id: str, filename: str, content: str) -> dict[str, Any]:
        """Stage a read-only text file into a session's bounded sandbox workspace."""
        sid = str(session_id or "").strip()
        if not sid:
            raise ValueError("session_id must be a non-empty string.")
        clean_name = _validate_workspace_filename(filename)
        if not isinstance(content, str):
            raise TypeError("Workspace file content must be a string.")

        existing = self._workspaces.get(sid, {})
        other_bytes = sum(
            len(val.encode("utf-8")) for key, val in existing.items() if key != clean_name
        )
        remaining_bytes = self.max_workspace_session_bytes - other_bytes
        if remaining_bytes <= 0 and content:
            raise ValueError(
                f"Session '{sid}' workspace capacity exceeded "
                f"(max {self.max_workspace_session_bytes} bytes total)."
            )

        bounded = _truncate_utf8(content, min(self.max_workspace_file_bytes, remaining_bytes))
        self._workspaces.setdefault(sid, {})[clean_name] = bounded
        return {
            "session_id": sid,
            "filename": clean_name,
            "char_count": len(bounded),
        }

    def list_workspace_files(self, session_id: str) -> list[dict[str, Any]]:
        """List staged read-only workspace files for `session_id`."""
        files = self._workspaces.get(session_id, {})
        return [
            {"filename": name, "char_count": len(text)}
            for name, text in files.items()
        ]

    def clear_workspace(self, session_id: str) -> None:
        """Remove all staged workspace files for `session_id`."""
        self._workspaces.pop(session_id, None)

    @staticmethod
    def audit_ast(code: str) -> ast.Module:
        try:
            tree = ast.parse(code, mode="exec")
        except SyntaxError as exc:
            raise SyntaxError(f"Python syntax error at line {exc.lineno}: {exc.msg}") from exc

        for node in ast.walk(tree):
            # 1. Block non-whitelisted imports
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root not in _ALLOWED_IMPORTS:
                        raise SandboxSecurityError(
                            f"Import of '{alias.name}' is forbidden in sandbox. Allowed: {sorted(_ALLOWED_IMPORTS)}"
                        )
            elif isinstance(node, ast.ImportFrom):
                root = (node.module or "").split(".")[0]
                if root not in _ALLOWED_IMPORTS:
                    raise SandboxSecurityError(
                        f"Import from '{node.module}' is forbidden in sandbox."
                    )
            # 2. Block ALL single/double underscore private & dunder attributes + str.format reflection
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
        active_files: dict[str, str] | None
        if workspace_files is not None:
            active_files = workspace_files
        else:
            turn_ctx = current_turn_context.get()
            active_files = (
                self._workspaces.get(turn_ctx.session_id) if turn_ctx is not None else None
            )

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
