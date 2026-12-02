from __future__ import annotations

import fnmatch
import json
import re
import threading
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

from pyharness.security.auth import Principal

_MAX_REGEX_SCAN_CHARS = 100_000
_SQL_ARG_KEYS: frozenset[str] = frozenset({"sql", "query", "statement"})
_DOLLAR_TAG_RE = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$")


class PolicyAction(StrEnum):
    """Decision outcome produced by the dynamic Access Control Policy (ACP) engine."""

    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class PolicyMode(StrEnum):
    """Execution mode for a policy rule: enforced or shadow-audit only."""

    ENFORCE = "enforce"
    AUDIT = "audit"


@lru_cache(maxsize=512)
def _compile_regex(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE | re.DOTALL)


class PolicyRule(BaseModel):
    """Declarative rule governing tool execution based on role and argument patterns."""

    id: str
    description: str = ""
    mode: PolicyMode = PolicyMode.ENFORCE
    action: PolicyAction
    tools: list[str]
    roles: list[str] = Field(default_factory=list)
    exclude_roles: list[str] = Field(default_factory=list)
    arg_patterns: dict[str, str] = Field(default_factory=dict)
    require_absent_patterns: dict[str, str] = Field(default_factory=dict)
    required_approver_roles: list[str] = Field(
        default_factory=lambda: ["approver", "admin"]
    )
    reason: str = ""

    @field_validator("arg_patterns", "require_absent_patterns")
    @classmethod
    def _validate_regex_patterns(cls, patterns: dict[str, str]) -> dict[str, str]:
        for arg_key, pattern in patterns.items():
            if not isinstance(pattern, str):
                raise ValueError(
                    f"Regex pattern for argument {arg_key!r} must be a string."
                )
            try:
                _compile_regex(pattern)
            except re.error as exc:
                raise ValueError(
                    f"Invalid regex pattern for argument {arg_key!r}: {exc}"
                ) from exc
        return patterns


class PolicyAuditMatch(BaseModel):
    """Shadow-mode audit match recorded without altering the enforced decision."""

    rule_id: str
    would_action: PolicyAction
    reason: str


class PolicyEvaluation(BaseModel):
    """Result of evaluating all rules against a principal and tool invocation."""

    action: PolicyAction
    matched_rule_id: str | None = None
    mode: PolicyMode = PolicyMode.ENFORCE
    reason: str = ""
    required_approver_roles: list[str] = Field(
        default_factory=lambda: ["approver", "admin"]
    )
    audit_matches: list[PolicyAuditMatch] = Field(default_factory=list)


_ACTION_PRECEDENCE: dict[PolicyAction, int] = {
    PolicyAction.ALLOW: 1,
    PolicyAction.ASK: 2,
    PolicyAction.DENY: 3,
}


def _fallback_strip_comments_and_literals(
    sql: str,
    *,
    preserve_literals: bool = False,
) -> str:
    """
    Single-pass SQL lexer neutralizing comments and string literals while preserving
    quoted identifiers so comment-truncation (`"a--b" FROM secret`) and literal-smuggling
    (`DELETE FROM t RETURNING 'WHERE'`) cannot bypass policy regexes.

    Supports:
    - ANSI single-quoted strings (`'...'` with `''` escapes) and PostgreSQL `E'...'`
    - PostgreSQL dollar-quoted strings (`$$...$$`, `$tag$...$tag$`)
    - Double-quoted (`"..."`), backtick (`` `...` ``), and bracketed (`[...]`) identifiers
    - `--` and MySQL `#` single-line comments
    - Standard / nested `/* ... */` block comments (closed or unclosed)
    - MySQL executable comments `/*!50000 ... */` (unwrapped so payload is inspected!)
    """
    if not sql:
        return ""
    out: list[str] = []
    n = len(sql)
    i = 0
    mysql_exec_depth = 0

    while i < n:
        ch = sql[i]

        # Closing delimiter of an unwrapped MySQL executable comment `/*!50000 ... */`
        if mysql_exec_depth > 0 and ch == "*" and i + 1 < n and sql[i + 1] == "/":
            mysql_exec_depth -= 1
            out.append(" ")
            i += 2
            continue

        # Single-line `--` comment
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            i += 2
            while i < n and sql[i] not in ("\n", "\r"):
                i += 1
            out.append(" ")
            continue

        # MySQL single-line `#` comment
        if ch == "#":
            i += 1
            while i < n and sql[i] not in ("\n", "\r"):
                i += 1
            out.append(" ")
            continue

        # Block comment `/* ... */` or MySQL executable comment `/*!50000 ... */`
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            if i + 2 < n and sql[i + 2] == "!":
                # Unwrap MySQL executable comment: skip `/*!` and optional version digits
                i += 3
                while i < n and sql[i].isdigit():
                    i += 1
                mysql_exec_depth += 1
                out.append(" ")
                continue
            depth = 1
            i += 2
            while i < n and depth > 0:
                if sql[i] == "/" and i + 1 < n and sql[i + 1] == "*":
                    depth += 1
                    i += 2
                elif sql[i] == "*" and i + 1 < n and sql[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    i += 1
            out.append(" ")
            continue

        # PostgreSQL escape string `E'...'` / `e'...'`
        if (
            ch in ("E", "e")
            and i + 1 < n
            and sql[i + 1] == "'"
            and (i == 0 or not (sql[i - 1].isalnum() or sql[i - 1] == "_"))
        ):
            start = i
            i += 2
            while i < n:
                if sql[i] == "\\" and i + 1 < n:
                    i += 2
                elif sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    i += 1
            out.append(sql[start:i] if preserve_literals else " '' ")
            continue

        # Single-quoted SQL string literal `'...'` (with `''` escapes)
        if ch == "'":
            start = i
            i += 1
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    i += 1
            out.append(sql[start:i] if preserve_literals else " '' ")
            continue

        # PostgreSQL dollar-quoted string literal `$tag$...$tag$` / `$$...$$`
        if ch == "$":
            tag_match = _DOLLAR_TAG_RE.match(sql, i)
            if tag_match is not None:
                tag = tag_match.group(0)
                start = i
                end_idx = sql.find(tag, i + len(tag))
                if end_idx == -1:
                    i = n
                else:
                    i = end_idx + len(tag)
                out.append(sql[start:i] if preserve_literals else " '' ")
                continue

        # Double-quoted identifier `"..."` (preserve identifier; prevent comment truncation!)
        if ch == '"':
            start = i
            i += 1
            while i < n:
                if sql[i] == '"':
                    if i + 1 < n and sql[i + 1] == '"':
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    i += 1
            out.append(sql[start:i])
            continue

        # Backtick identifier `` `...` `` (MySQL; preserve identifier; prevent comment truncation!)
        if ch == "`":
            start = i
            i += 1
            while i < n:
                if sql[i] == "`":
                    if i + 1 < n and sql[i + 1] == "`":
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    i += 1
            out.append(sql[start:i])
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def _fallback_analyze_sql(sql: str) -> dict[str, Any]:
    skeleton = _fallback_strip_comments_and_literals(sql, preserve_literals=False)
    trimmed = skeleton.strip().rstrip(";").strip()
    first_match = re.match(r"([A-Za-z_]+)", trimmed)
    return {
        "skeleton": skeleton,
        "has_multiple_statements": ";" in trimmed,
        "first_keyword": first_match.group(1).upper() if first_match else "",
    }


try:
    from pyharness.sandbox.sql_lexer import (  # type: ignore[import-not-found]
        analyze_sql,
        strip_comments_and_literals,
    )
except ImportError:
    analyze_sql = _fallback_analyze_sql
    strip_comments_and_literals = _fallback_strip_comments_and_literals


def _strip_sql_comments(sql: str) -> str:
    """Strip SQL comments and neutralize string literals via the single-pass SQL lexer."""
    return strip_comments_and_literals(sql, preserve_literals=False)


def _sanitize_sql_fields(obj: Any) -> Any:
    if isinstance(obj, dict):
        sanitized: dict[str, Any] = {}
        for k, v in obj.items():
            if isinstance(k, str) and k.lower() in _SQL_ARG_KEYS and isinstance(v, str):
                sanitized[k] = _strip_sql_comments(v)
            else:
                sanitized[k] = _sanitize_sql_fields(v)
        return sanitized
    if isinstance(obj, list):
        return [_sanitize_sql_fields(item) for item in obj]
    return obj


def _extract_arg_target(arguments: dict[str, Any], key: str) -> str:
    if key == "*":
        has_sql_field = any(
            isinstance(k, str) and k.lower() in _SQL_ARG_KEYS for k in arguments
        )
        payload = _sanitize_sql_fields(arguments) if has_sql_field else arguments
        text = json.dumps(payload, ensure_ascii=False, default=str)
    else:
        value = arguments.get(key)
        if value is None:
            return ""
        text = str(value)
        if key.lower() in _SQL_ARG_KEYS:
            text = _strip_sql_comments(text)
    if len(text) > _MAX_REGEX_SCAN_CHARS:
        return text[:_MAX_REGEX_SCAN_CHARS]
    return text


def _merge_approver_roles(rules: list[PolicyRule]) -> list[str]:
    """Merge required approver roles across tied ASK rules via strict intersection."""
    if not rules:
        return ["approver", "admin"]
    first_roles = list(rules[0].required_approver_roles or ["approver", "admin"])
    if len(rules) == 1:
        return first_roles
    common = set(first_roles)
    for rule in rules[1:]:
        common.intersection_update(rule.required_approver_roles or ["approver", "admin"])
    ordered = [role for role in first_roles if role in common]
    if ordered:
        return ordered
    return ["admin"]


class PolicyEngine:
    """
    Dynamic Access Control Policy (ACP) evaluator.

    - Evaluates ALL configured rules on every tool call.
    - Matching `AUDIT` rules are recorded in `audit_matches` without affecting the action.
    - Matching `ENFORCE` rules resolve using strict safety precedence: DENY > ASK > ALLOW.
    - Tied `ASK` rules merge `required_approver_roles` via strict intersection (falling back to `["admin"]`).
    """

    def __init__(
        self,
        rules: list[PolicyRule] | None = None,
        default_action: PolicyAction = PolicyAction.ALLOW,
        *,
        fail_closed_anonymous: bool = False,
    ) -> None:
        self._lock = threading.RLock()
        self.rules: list[PolicyRule] = list(rules or [])
        self.default_action = default_action
        self.fail_closed_anonymous = bool(fail_closed_anonymous)

    def list_rules(self) -> list[dict[str, Any]]:
        """Return JSON-serializable snapshots of all currently active policy rules."""
        with self._lock:
            return [r.model_dump(mode="json") for r in self.rules]

    def add_rule(self, rule: PolicyRule) -> PolicyRule:
        """Hot-add a policy rule or replace an existing rule with the same `id` in place."""
        validated = rule if isinstance(rule, PolicyRule) else PolicyRule.model_validate(rule)
        with self._lock:
            for idx, existing in enumerate(self.rules):
                if existing.id == validated.id:
                    self.rules[idx] = validated
                    return validated
            self.rules.append(validated)
            return validated

    def remove_rule(self, rule_id: str) -> bool:
        """Hot-remove a policy rule by `id`, returning True if found and removed."""
        with self._lock:
            for idx, existing in enumerate(self.rules):
                if existing.id == rule_id:
                    del self.rules[idx]
                    return True
            return False

    @classmethod
    def from_yaml(
        cls,
        path: str | Path,
        *,
        fail_closed_anonymous: bool = False,
    ) -> PolicyEngine:
        policy_path = Path(path)
        raw_text = policy_path.read_text(encoding="utf-8")
        data = yaml.safe_load(raw_text) or {}
        if not isinstance(data, dict):
            raise ValueError(f"Policy file {policy_path} must contain a YAML mapping.")

        raw_default = data.get("default_action", PolicyAction.ALLOW)
        default_action = PolicyAction(raw_default)

        raw_rules = data.get("rules", [])
        if not isinstance(raw_rules, list):
            raise ValueError(f"Policy file {policy_path} 'rules' field must be a list.")

        rules = [PolicyRule.model_validate(item) for item in raw_rules]
        return cls(
            rules=rules,
            default_action=default_action,
            fail_closed_anonymous=fail_closed_anonymous,
        )

    @staticmethod
    def _matches_tool_and_args(
        rule: PolicyRule,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> bool:
        if not rule.tools or not any(
            fnmatch.fnmatchcase(tool_name, pattern) for pattern in rule.tools
        ):
            return False

        # All required argument patterns must match.
        for arg_key, pattern in rule.arg_patterns.items():
            target = _extract_arg_target(arguments, arg_key)
            if _compile_regex(pattern).search(target) is None:
                return False

        # All require_absent_patterns must NOT match.
        for arg_key, pattern in rule.require_absent_patterns.items():
            target = _extract_arg_target(arguments, arg_key)
            if _compile_regex(pattern).search(target) is not None:
                return False

        return True

    @staticmethod
    def _rule_matches(
        rule: PolicyRule,
        principal: Principal | None,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> bool:
        if not PolicyEngine._matches_tool_and_args(rule, tool_name, arguments):
            return False

        principal_roles: frozenset[str] = (
            principal.roles if principal is not None else frozenset()
        )

        # Exclude roles take precedence: if principal has any excluded role, skip rule.
        if rule.exclude_roles and principal_roles.intersection(rule.exclude_roles):
            return False

        # If roles are specified, principal must possess at least one listed role.
        if rule.roles and not principal_roles.intersection(rule.roles):
            return False

        return True

    def evaluate(
        self,
        principal: Principal | None,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> PolicyEvaluation:
        safe_args = arguments if isinstance(arguments, dict) else {}
        audit_matches: list[PolicyAuditMatch] = []
        winners: list[PolicyRule] = []
        winner_rank = 0
        anonymous_fail_closed_rule: PolicyRule | None = None

        with self._lock:
            rules_snapshot = list(self.rules)

        for rule in rules_snapshot:
            if not self._rule_matches(rule, principal, tool_name, safe_args):
                if (
                    self.fail_closed_anonymous
                    and principal is None
                    and rule.mode == PolicyMode.ENFORCE
                    and rule.action in {PolicyAction.DENY, PolicyAction.ASK}
                    and rule.roles
                    and self._matches_tool_and_args(rule, tool_name, safe_args)
                    and anonymous_fail_closed_rule is None
                ):
                    anonymous_fail_closed_rule = rule
                continue

            if rule.mode == PolicyMode.AUDIT:
                audit_matches.append(
                    PolicyAuditMatch(
                        rule_id=rule.id,
                        would_action=rule.action,
                        reason=rule.reason or rule.description,
                    )
                )
                continue

            rank = _ACTION_PRECEDENCE[rule.action]
            if rank > winner_rank:
                winners = [rule]
                winner_rank = rank
            elif rank == winner_rank and rank > 0:
                winners.append(rule)

        if anonymous_fail_closed_rule is not None and winner_rank < _ACTION_PRECEDENCE[PolicyAction.DENY]:
            return PolicyEvaluation(
                action=PolicyAction.DENY,
                matched_rule_id=anonymous_fail_closed_rule.id,
                mode=PolicyMode.ENFORCE,
                reason=(
                    f"Anonymous invocation denied by fail-closed role-scoped policy rule "
                    f"'{anonymous_fail_closed_rule.id}'."
                ),
                required_approver_roles=["admin"],
                audit_matches=audit_matches,
            )

        if winners:
            primary = winners[0]
            if primary.action == PolicyAction.ASK:
                approver_roles = _merge_approver_roles(winners)
            else:
                approver_roles = list(primary.required_approver_roles)
            reasons = [r.reason or r.description for r in winners if (r.reason or r.description)]
            unique_reasons = list(dict.fromkeys(reasons))
            combined_reason = "; ".join(unique_reasons) if len(unique_reasons) > 1 else (
                unique_reasons[0] if unique_reasons else ""
            )
            return PolicyEvaluation(
                action=primary.action,
                matched_rule_id=primary.id,
                mode=PolicyMode.ENFORCE,
                reason=combined_reason,
                required_approver_roles=approver_roles,
                audit_matches=audit_matches,
            )

        return PolicyEvaluation(
            action=self.default_action,
            matched_rule_id=None,
            mode=PolicyMode.ENFORCE,
            reason="No enforced policy rule matched; applying default action.",
            required_approver_roles=["approver", "admin"],
            audit_matches=audit_matches,
        )
