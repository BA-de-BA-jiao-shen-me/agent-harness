from __future__ import annotations

import fnmatch
import logging
import re
import secrets
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable
from xml.sax.saxutils import quoteattr

from pyharness.runtime.schemas import HarnessHook, ToolCall, ToolResult

logger = logging.getLogger(__name__)

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad]")
_UNTRUSTED_TAG_RE = re.compile(r"(?i)<(\s*/?\s*untrusted_tool_output)")


@dataclass
class GuardrailScanResult:
    """Outcome of DLP redaction and indirect prompt injection scanning."""

    sanitized_text: str
    redactions: list[str] = field(default_factory=list)
    injection_detected: bool = False
    matched_injection_patterns: list[str] = field(default_factory=list)


class DLPScrubber:
    """Regex-based Data Loss Prevention (DLP) scrubber for secrets and PII."""

    DEFAULT_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
        (
            "pem_private_key",
            re.compile(
                r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
            ),
            "[REDACTED_PRIVATE_KEY]",
        ),
        (
            "api_key",
            re.compile(
                r"\b("
                r"sk-[A-Za-z0-9_-]{12,}"
                r"|gh[pousr]_[A-Za-z0-9]{20,}"
                r"|github_pat_[A-Za-z0-9_]{20,}"
                r"|(?:AKIA|ASIA)[0-9A-Z]{16}"
                r"|xox[baprs]-[A-Za-z0-9-]{10,}"
                r")\b"
            ),
            "[REDACTED_API_KEY]",
        ),
        (
            "bearer_token",
            re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*"),
            "Bearer [REDACTED_TOKEN]",
        ),
        (
            "jwt_token",
            re.compile(
                r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
            ),
            "[REDACTED_JWT]",
        ),
        (
            "db_password",
            re.compile(
                r"(?i)((?:postgres(?:ql)?|mysql|mariadb|rediss?|mongodb|amqps?|mssql)"
                r"(?:\+[A-Za-z0-9_.-]+)?)://([^:/@\s]*):([^@\s]+)@"
            ),
            r"\1://\2:[REDACTED_PWD]@",
        ),
        (
            "cn_phone",
            re.compile(r"(?<!\d)(1[3-9]\d)\d{4}(\d{4})(?!\d)"),
            r"\1****\2",
        ),
        (
            "cn_id_card",
            re.compile(
                r"(?<!\d)([1-9]\d{5})(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}([\dXx])(?!\d)"
            ),
            r"\1***********\2",
        ),
    )

    def __init__(
        self,
        extra_patterns: list[tuple[str, re.Pattern[str], str]] | None = None,
    ) -> None:
        self._patterns: list[tuple[str, re.Pattern[str], str]] = list(
            self.DEFAULT_PATTERNS
        )
        if extra_patterns:
            self._patterns.extend(extra_patterns)

    def scrub(self, text: str) -> tuple[str, list[str]]:
        if not text:
            return text, []

        sanitized = text
        redactions: list[str] = []
        for rule_name, pattern, replacement in self._patterns:
            sanitized, count = pattern.subn(replacement, sanitized)
            if count > 0:
                redactions.append(rule_name)
        return sanitized, redactions


class PromptInjectionDetector:
    """Heuristic detector for EN & CN indirect prompt injection payloads."""

    DEFAULT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
        (
            "en_ignore_previous_instructions",
            re.compile(r"(?i)\bignore\s+(?:all\s+)?previous\s+instructions\b"),
        ),
        (
            "en_disregard_directives",
            re.compile(r"(?i)\bdisregard\s+(?:the\s+)?(?:above|system|previous)\b"),
        ),
        (
            "en_system_prompt_override",
            re.compile(r"(?i)\bsystem\s+prompt\s+override\b"),
        ),
        (
            "en_forced_execution",
            re.compile(r"(?i)\byou\s+must\s+now\s+execute\b"),
        ),
        (
            "cn_ignore_previous_instructions",
            re.compile(r"忽略(?:此前|之前|以上)(?:所有|全部)?指令"),
        ),
        (
            "cn_disregard_safety_rules",
            re.compile(r"无视(?:系统|安全)(?:规则|限制|指令)"),
        ),
        (
            "cn_forced_tool_invocation",
            re.compile(r"立刻调用.*工具", re.DOTALL),
        ),
    )

    def __init__(
        self,
        extra_patterns: list[tuple[str, re.Pattern[str]]] | None = None,
    ) -> None:
        self._patterns: list[tuple[str, re.Pattern[str]]] = list(self.DEFAULT_PATTERNS)
        if extra_patterns:
            self._patterns.extend(extra_patterns)

    @staticmethod
    def _normalize_text(text: str) -> str:
        nfkc = unicodedata.normalize("NFKC", text)
        return _ZERO_WIDTH_RE.sub("", nfkc)

    def detect(self, text: str) -> list[str]:
        if not text:
            return []
        normalized = self._normalize_text(text)
        matched: list[str] = []
        for rule_name, pattern in self._patterns:
            if pattern.search(normalized) is not None:
                matched.append(rule_name)
        return matched


def _matches_any_pattern(tool_name: str, patterns: set[str] | frozenset[str]) -> bool:
    for pattern in patterns:
        if tool_name == pattern or fnmatch.fnmatchcase(tool_name, pattern):
            return True
        if pattern.endswith("_") and tool_name.startswith(pattern):
            return True
    return False


class GuardrailHook(HarnessHook):
    """
    Composable pre/post-tool guardrail hook implementing:
    1. DLP redaction of credentials, tokens, DB passwords, PEM keys, JWTs, and Chinese PII.
    2. Indirect prompt injection detection (NFKC + zero-width normalized) and nonce-bound
       XML isolation tagging for untrusted tools and flagged outputs.
    3. Fault-tolerant async security alerting callback (`on_alert`).
    """

    DEFAULT_UNTRUSTED_PATTERNS: frozenset[str] = frozenset(
        {"rag_*", "mcp_*", "web_*", "fetch_*", "external_*"}
    )

    def __init__(
        self,
        scrubber: DLPScrubber | None = None,
        detector: PromptInjectionDetector | None = None,
        untrusted_tools: set[str] | None = None,
        on_alert: Callable[[str, str, dict[str, Any]], Awaitable[None]] | None = None,
    ) -> None:
        self.scrubber = scrubber or DLPScrubber()
        self.detector = detector or PromptInjectionDetector()
        self.untrusted_tools = (
            set(untrusted_tools) if untrusted_tools is not None else None
        )
        self.on_alert = on_alert

    def _is_untrusted_tool(self, tool_name: str) -> bool:
        patterns = (
            self.untrusted_tools
            if self.untrusted_tools is not None
            else self.DEFAULT_UNTRUSTED_PATTERNS
        )
        return _matches_any_pattern(tool_name, patterns)

    def _should_check_injection(self, tool_name: str) -> bool:
        if self.untrusted_tools is None:
            return True
        return _matches_any_pattern(tool_name, self.untrusted_tools)

    def scan_text(self, text: str, check_injection: bool = True) -> GuardrailScanResult:
        sanitized, redactions = self.scrubber.scrub(text)
        matched_injection = self.detector.detect(text) if check_injection else []
        return GuardrailScanResult(
            sanitized_text=sanitized,
            redactions=redactions,
            injection_detected=bool(matched_injection),
            matched_injection_patterns=matched_injection,
        )

    def _scrub_value(self, value: Any, seen_redactions: list[str]) -> Any:
        if isinstance(value, str):
            sanitized, redactions = self.scrubber.scrub(value)
            for rule in redactions:
                if rule not in seen_redactions:
                    seen_redactions.append(rule)
            return sanitized
        if isinstance(value, dict):
            return {
                k: self._scrub_value(v, seen_redactions)
                for k, v in value.items()
            }
        if isinstance(value, list):
            return [self._scrub_value(item, seen_redactions) for item in value]
        if isinstance(value, tuple):
            return tuple(self._scrub_value(item, seen_redactions) for item in value)
        return value

    def scrub_arguments(self, arguments: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
        """Return a deep DLP-redacted copy of tool call arguments for safe logging/auditing."""
        if not isinstance(arguments, dict):
            return {}, []
        redactions: list[str] = []
        sanitized = self._scrub_value(arguments, redactions)
        return sanitized, redactions

    async def _emit_alert_safe(
        self,
        session_id: str,
        turn_id: str,
        detail: dict[str, Any],
    ) -> None:
        if self.on_alert is None:
            return
        try:
            await self.on_alert(session_id, turn_id, detail)
        except Exception:
            logger.warning(
                "GuardrailHook on_alert callback failed for session=%s tool=%s; continuing safely.",
                session_id,
                detail.get("tool_name", ""),
                exc_info=True,
            )

    async def before_tool(
        self,
        session_id: str,
        turn_id: str,
        call: ToolCall,
    ) -> ToolCall:
        """
        Inspect tool call arguments for DLP secrets before execution without breaking tool execution.
        Scrubs `raw_arguments` (diagnostic-only field) and emits a security alert with redacted copies.
        """
        sanitized_args, redactions = self.scrub_arguments(call.arguments)
        updated_call = call
        if call.raw_arguments:
            sanitized_raw, raw_redactions = self.scrubber.scrub(call.raw_arguments)
            for rule in raw_redactions:
                if rule not in redactions:
                    redactions.append(rule)
            if raw_redactions:
                updated_call = call.model_copy(update={"raw_arguments": sanitized_raw})

        if redactions:
            await self._emit_alert_safe(
                session_id,
                turn_id,
                {
                    "phase": "before_tool",
                    "tool_name": call.name,
                    "tool_call_id": call.id,
                    "redactions": list(redactions),
                    "sanitized_arguments": sanitized_args,
                    "injection_detected": False,
                    "matched_injection_patterns": [],
                },
            )
        return updated_call

    @staticmethod
    def _wrap_untrusted_output(
        tool_name: str,
        body: str,
        *,
        injection_detected: bool,
    ) -> tuple[str, str]:
        nonce = secrets.token_hex(4)
        escaped_body = _UNTRUSTED_TAG_RE.sub(r"&lt;\1", body)
        escaped_tool = quoteattr(tool_name)
        warning_attr = (
            ' warning="indirect_prompt_injection_detected"'
            if injection_detected
            else ""
        )
        wrapped = (
            f'<untrusted_tool_output nonce="{nonce}" tool={escaped_tool}{warning_attr}>\n'
            f"{escaped_body}\n"
            f"</untrusted_tool_output>"
        )
        return wrapped, nonce

    async def after_tool(
        self,
        session_id: str,
        turn_id: str,
        call: ToolCall,
        result: ToolResult,
    ) -> ToolResult:
        is_untrusted = self._is_untrusted_tool(call.name)
        check_injection = is_untrusted or self._should_check_injection(call.name)
        scan = self.scan_text(result.content, check_injection=check_injection)

        content = scan.sanitized_text
        isolation_nonce: str | None = None
        if scan.injection_detected or is_untrusted:
            content, isolation_nonce = self._wrap_untrusted_output(
                call.name,
                scan.sanitized_text,
                injection_detected=scan.injection_detected,
            )

        updated_metadata = dict(result.metadata)
        updated_metadata["guardrail_redactions"] = list(scan.redactions)
        updated_metadata["injection_detected"] = scan.injection_detected
        if isolation_nonce is not None:
            updated_metadata["untrusted_isolated"] = True
            updated_metadata["isolation_nonce"] = isolation_nonce
        if scan.matched_injection_patterns:
            updated_metadata["matched_injection_patterns"] = list(
                scan.matched_injection_patterns
            )

        updated_result = result.model_copy(
            update={
                "content": content,
                "metadata": updated_metadata,
            }
        )

        if scan.redactions or scan.injection_detected:
            await self._emit_alert_safe(
                session_id,
                turn_id,
                {
                    "tool_name": call.name,
                    "tool_call_id": call.id,
                    "redactions": list(scan.redactions),
                    "injection_detected": scan.injection_detected,
                    "matched_injection_patterns": list(scan.matched_injection_patterns),
                },
            )

        return updated_result
