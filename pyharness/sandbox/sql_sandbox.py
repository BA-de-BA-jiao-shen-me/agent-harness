from __future__ import annotations

import base64
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from pyharness.runtime.engine import ToolRegistry
from pyharness.runtime.schemas import RiskLevel, ToolSpec
from pyharness.sandbox.sql_lexer import analyze_sql, strip_comments_and_literals

_FORBIDDEN_READONLY_KEYWORDS: frozenset[str] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "CREATE",
        "REPLACE",
        "TRUNCATE",
        "ATTACH",
        "DETACH",
        "PRAGMA",
        "VACUUM",
        "BEGIN",
        "COMMIT",
        "ROLLBACK",
        "SAVEPOINT",
        "RELEASE",
        "REINDEX",
        "ANALYZE",
    }
)

_FORBIDDEN_MUTATING_KEYWORDS: frozenset[str] = frozenset(
    {
        "ATTACH",
        "DETACH",
        "PRAGMA",
        "BEGIN",
        "COMMIT",
        "ROLLBACK",
        "SAVEPOINT",
        "RELEASE",
        "VACUUM",
    }
)

_ALLOWED_AUTHORIZER_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
}
if hasattr(sqlite3, "SQLITE_RECURSIVE"):
    _ALLOWED_AUTHORIZER_ACTIONS.add(sqlite3.SQLITE_RECURSIVE)

# Strict allowlist of safe read-only SQLite scalar, aggregate, date/time, math,
# JSON, and window functions. Explicitly excludes memory/DoS/RCE functions such as
# `zeroblob`, `randomblob`, `printf`, `format`, `load_extension`, `edit`, `fts3_tokenizer`.
_ALLOWED_READONLY_SQLITE_FUNCTIONS: frozenset[str] = frozenset(
    {
        # Aggregates
        "avg",
        "count",
        "group_concat",
        "max",
        "min",
        "string_agg",
        "sum",
        "total",
        # Core / String
        "abs",
        "char",
        "coalesce",
        "concat",
        "concat_ws",
        "glob",
        "hex",
        "ifnull",
        "iif",
        "instr",
        "length",
        "like",
        "likelihood",
        "likely",
        "lower",
        "ltrim",
        "nullif",
        "octet_length",
        "quote",
        "replace",
        "round",
        "rtrim",
        "sign",
        "substr",
        "substring",
        "trim",
        "typeof",
        "unhex",
        "unicode",
        "unlikely",
        "upper",
        # Date / Time
        "date",
        "datetime",
        "julianday",
        "strftime",
        "time",
        "timediff",
        "unixepoch",
        # Math
        "acos",
        "acosh",
        "asin",
        "asinh",
        "atan",
        "atan2",
        "atanh",
        "ceil",
        "ceiling",
        "cos",
        "cosh",
        "degrees",
        "exp",
        "floor",
        "ln",
        "log",
        "log10",
        "log2",
        "mod",
        "pi",
        "pow",
        "power",
        "radians",
        "sin",
        "sinh",
        "sqrt",
        "tan",
        "tanh",
        "trunc",
        # JSON
        "json",
        "json_array",
        "json_array_length",
        "json_error_position",
        "json_extract",
        "json_group_array",
        "json_group_object",
        "json_insert",
        "json_object",
        "json_patch",
        "json_pretty",
        "json_quote",
        "json_remove",
        "json_replace",
        "json_set",
        "json_type",
        "json_valid",
        "jsonb",
        "jsonb_array",
        "jsonb_extract",
        "jsonb_group_array",
        "jsonb_group_object",
        "jsonb_insert",
        "jsonb_object",
        "jsonb_patch",
        "jsonb_remove",
        "jsonb_replace",
        "jsonb_set",
        # Window
        "cume_dist",
        "dense_rank",
        "first_value",
        "lag",
        "last_value",
        "lead",
        "nth_value",
        "ntile",
        "percent_rank",
        "rank",
        "row_number",
    }
)

_DEFAULT_MAX_RESPONSE_BYTES = 512 * 1024  # 512 KB serialized JSON cap


def _strip_sql_literals_and_comments(sql: str) -> str:
    """Strip SQL comments & literals via the dialect-aware single-pass SQL lexer."""
    return strip_comments_and_literals(sql, preserve_literals=False)


def _readonly_authorizer(
    action_code: int,
    arg1: str | None,
    arg2: str | None,
    _db_name: str | None,
    _trigger_name: str | None,
) -> int:
    if action_code == sqlite3.SQLITE_FUNCTION:
        func_name = (arg2 or "").strip().lower()
        return (
            sqlite3.SQLITE_OK
            if func_name in _ALLOWED_READONLY_SQLITE_FUNCTIONS
            else sqlite3.SQLITE_DENY
        )
    if action_code in _ALLOWED_AUTHORIZER_ACTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _sanitize_sql_value(value: Any) -> Any:
    """Convert non-JSON-serializable SQLite cell values (bytes/memoryview) safely."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        preview = base64.b64encode(raw[:64]).decode("ascii")
        suffix = "..." if len(raw) > 64 else ""
        return f"<blob:{len(raw)}B:b64:{preview}{suffix}>"
    return value


class SQLSafetyError(ValueError):
    """Raised when a SQL statement violates read-only engine authorizer or anti-injection policy."""


class SQLSandbox:
    """
    Kernel-Governed SQL Analytics Sandbox supporting:
    1. Schema introspection (`inspect_sql_schema`) with safely double-quoted table names.
    2. Read-only SELECT execution (`query_sql_readonly`) enforced by:
       - Dialect-aware single-pass SQL lexical pre-validation (`sql_lexer.analyze_sql`),
       - Per-query isolated read-only SQLite URI connection + `PRAGMA query_only = ON` + `busy_timeout`,
       - C-engine `conn.set_authorizer()` strict action & function allowlist,
       - `conn.set_progress_handler()` VM opcode deadline interrupting infinite recursive CTEs,
       - `cursor.fetchmany(max_rows + 1)` hard row cap + serialized response byte cap.
    3. Mutating SQL execution (`execute_mutating_sql`) serialized under `threading.RLock`,
       protected by `set_progress_handler` timeout + automatic rollback on error + blocklist for
       `ATTACH`/`PRAGMA`/`BEGIN`, and gated at `RiskLevel.HIGH` via `ApprovalBroker`.
    """

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        max_rows: int = 100,
        query_timeout_seconds: float = 3.0,
        *,
        max_response_bytes: int = _DEFAULT_MAX_RESPONSE_BYTES,
    ) -> None:
        self.max_rows = max_rows
        self.query_timeout_seconds = query_timeout_seconds
        self.max_response_bytes = max(1024, int(max_response_bytes))
        self._write_lock = threading.RLock()

        raw_path = str(db_path)
        if raw_path == ":memory:":
            self._is_memory = True
            self._rw_uri = f"file:pyharness_sql_{uuid.uuid4().hex}?mode=memory&cache=shared"
            self._ro_uri = self._rw_uri
            self._anchor_conn = sqlite3.connect(self._rw_uri, uri=True, check_same_thread=False)
        else:
            self._is_memory = False
            resolved = Path(raw_path).resolve()
            resolved.parent.mkdir(parents=True, exist_ok=True)
            self._rw_uri = resolved.as_uri()
            self._ro_uri = f"{resolved.as_uri()}?mode=ro"
            self._anchor_conn = sqlite3.connect(str(resolved), check_same_thread=False)

        self._anchor_conn.row_factory = sqlite3.Row
        busy_ms = max(100, int(self.query_timeout_seconds * 1000))
        self._anchor_conn.execute(f"PRAGMA busy_timeout = {busy_ms}")

    def _open_readonly_connection(self, deadline: float) -> sqlite3.Connection:
        conn = sqlite3.connect(self._ro_uri, uri=True, check_same_thread=False)
        try:
            conn.row_factory = sqlite3.Row
            busy_ms = max(100, int(self.query_timeout_seconds * 1000))
            conn.execute(f"PRAGMA busy_timeout = {busy_ms}")
            conn.execute("PRAGMA query_only = ON")
            conn.set_authorizer(_readonly_authorizer)

            def _progress_guard() -> int:
                return 1 if time.perf_counter() > deadline else 0

            conn.set_progress_handler(_progress_guard, 2000)
            return conn
        except Exception:
            conn.close()
            raise

    def seed_demo_enterprise_data(self) -> None:
        """Populate realistic industrial/operations demo tables for testing and benchmarks."""
        with self._write_lock:
            cur = self._anchor_conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS equipment_incidents (
                    incident_id TEXT PRIMARY KEY,
                    region TEXT NOT NULL,
                    device_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    downtime_minutes INTEGER NOT NULL,
                    reported_month TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS monthly_sla_metrics (
                    month TEXT PRIMARY KEY,
                    region TEXT NOT NULL,
                    uptime_pct REAL NOT NULL,
                    mttr_minutes REAL NOT NULL
                );
                DELETE FROM equipment_incidents;
                DELETE FROM monthly_sla_metrics;
                INSERT INTO equipment_incidents VALUES
                    ('INC-01', '金山A区', '高压断路器', 'high', 95, '2026-08'),
                    ('INC-02', '金山A区', '压力传感器', 'medium', 35, '2026-08'),
                    ('INC-03', '张江片区', '高压断路器', 'high', 120, '2026-09'),
                    ('INC-04', '金山B区', '气体探头', 'high', 60, '2026-09'),
                    ('INC-05', '张江片区', '配电变压器', 'low', 15, '2026-10'),
                    ('INC-06', '金山A区', '高压断路器', 'high', 80, '2026-10');
                INSERT INTO monthly_sla_metrics VALUES
                    ('2026-08', '金山A区', 99.42, 65.0),
                    ('2026-09', '张江片区', 99.18, 90.0),
                    ('2026-10', '金山A区', 99.68, 47.5);
                """
            )
            self._anchor_conn.commit()

    def inspect_schema(self) -> str:
        with self._write_lock:
            tables = self._anchor_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            schema_desc: dict[str, list[dict[str, str | bool]]] = {}
            for row in tables:
                tname = str(row["name"])
                safe_tname = tname.replace('"', '""')
                cols = self._anchor_conn.execute(f'PRAGMA table_info("{safe_tname}")').fetchall()
                schema_desc[tname] = [
                    {"column": c["name"], "type": c["type"], "pk": bool(c["pk"])}
                    for c in cols
                ]
        return json.dumps(schema_desc, ensure_ascii=False, indent=2)

    @staticmethod
    def _validate_readonly_sql(sql: str) -> str:
        analysis = analyze_sql(sql)
        if analysis.statement_count == 0:
            raise SQLSafetyError("SQL query cannot be empty.")
        if analysis.statement_count != 1:
            raise SQLSafetyError("Multi-statement SQL is blocked for security.")
        if analysis.first_keyword not in {"SELECT", "WITH"}:
            raise SQLSafetyError("Only SELECT / WITH read-only queries are permitted here.")
        forbidden = analysis.keywords & _FORBIDDEN_READONLY_KEYWORDS
        if forbidden:
            raise SQLSafetyError(
                f"Forbidden SQL keyword in read-only sandbox: {sorted(forbidden)[0]}"
            )
        return sql.strip().rstrip(";").strip()

    def _serialize_bounded_result(
        self,
        rows: list[dict[str, Any]],
        truncated: bool,
        executed_sql: str,
    ) -> str:
        def _dump(cur_rows: list[dict[str, Any]], is_trunc: bool) -> str:
            return json.dumps(
                {
                    "row_count": len(cur_rows),
                    "truncated": is_trunc,
                    "rows": cur_rows,
                    "executed_sql": executed_sql,
                },
                ensure_ascii=False,
            )

        serialized = _dump(rows, truncated)
        if len(serialized.encode("utf-8")) <= self.max_response_bytes:
            return serialized

        # Iteratively drop trailing rows until within response byte cap
        kept = list(rows)
        while kept:
            kept.pop()
            candidate = _dump(kept, True)
            if len(candidate.encode("utf-8")) <= self.max_response_bytes:
                return candidate

        return json.dumps(
            {
                "row_count": 0,
                "truncated": True,
                "rows": [],
                "executed_sql": executed_sql[:1024],
                "warning": f"Query result exceeded max response size ({self.max_response_bytes} bytes).",
            },
            ensure_ascii=False,
        )

    def query_readonly(self, sql: str) -> str:
        cleaned = self._validate_readonly_sql(sql)
        deadline = time.perf_counter() + self.query_timeout_seconds
        ro_conn = self._open_readonly_connection(deadline)
        try:
            cur = ro_conn.execute(cleaned)
            fetched = cur.fetchmany(self.max_rows + 1)
            truncated = len(fetched) > self.max_rows
            rows = [
                {k: _sanitize_sql_value(r[k]) for k in r.keys()}
                for r in fetched[: self.max_rows]
            ]
            return self._serialize_bounded_result(rows, truncated, cleaned)
        except sqlite3.DatabaseError as exc:
            msg = str(exc)
            if "not authorized" in msg.lower() or "attempt to write a readonly database" in msg.lower():
                raise SQLSafetyError(f"SQLite kernel authorizer blocked non-readonly action: {exc}") from exc
            if "interrupted" in msg.lower():
                raise SQLSafetyError(
                    f"SQL query exceeded timeout ({self.query_timeout_seconds}s) and was interrupted."
                ) from exc
            raise
        finally:
            ro_conn.close()

    def execute_mutating(self, sql: str) -> str:
        analysis = analyze_sql(sql)
        if analysis.statement_count == 0:
            raise SQLSafetyError("SQL statement cannot be empty.")
        if analysis.statement_count != 1:
            raise SQLSafetyError("Multi-statement SQL is blocked even for approved mutations.")
        forbidden = analysis.keywords & _FORBIDDEN_MUTATING_KEYWORDS
        if forbidden:
            raise SQLSafetyError(
                f"Forbidden SQL statement keyword in mutating sandbox: {sorted(forbidden)[0]}"
            )
        cleaned = sql.strip().rstrip(";").strip()

        deadline = time.perf_counter() + self.query_timeout_seconds

        def _progress_guard() -> int:
            return 1 if time.perf_counter() > deadline else 0

        with self._write_lock:
            self._anchor_conn.set_progress_handler(_progress_guard, 2000)
            try:
                cur = self._anchor_conn.execute(cleaned)
                self._anchor_conn.commit()
                affected = cur.rowcount
            except sqlite3.DatabaseError as exc:
                try:
                    self._anchor_conn.rollback()
                except Exception:
                    pass
                if "interrupted" in str(exc).lower():
                    raise SQLSafetyError(
                        f"Mutating SQL exceeded timeout ({self.query_timeout_seconds}s) and was interrupted."
                    ) from exc
                raise
            except Exception:
                try:
                    self._anchor_conn.rollback()
                except Exception:
                    pass
                raise
            finally:
                self._anchor_conn.set_progress_handler(None, 0)
        return json.dumps({"affected_rows": affected, "executed_sql": cleaned}, ensure_ascii=False)

    def register_tools(self, registry: ToolRegistry) -> None:
        registry.register(
            ToolSpec(
                name="inspect_sql_schema",
                description="查看当前业务数据库的所有表名和字段结构（写 SQL 前必须先调用）",
                parameters={"type": "object", "properties": {}, "required": []},
                risk_level=RiskLevel.LOW,
            ),
            self.inspect_schema,
        )
        registry.register(
            ToolSpec(
                name="query_sql_readonly",
                description="在 SQLite 内核级 Authorizer 只读安全沙箱中执行 SELECT/WITH 查询，自动拦截写操作与慢查询",
                parameters={
                    "type": "object",
                    "properties": {"sql": {"type": "string", "description": "单条 SELECT SQL 语句"}},
                    "required": ["sql"],
                },
                risk_level=RiskLevel.LOW,
            ),
            self.query_readonly,
        )
        registry.register(
            ToolSpec(
                name="execute_mutating_sql",
                description="执行写库 SQL（UPDATE/DELETE/INSERT），高危操作将自动挂起等待人工审批",
                parameters={
                    "type": "object",
                    "properties": {"sql": {"type": "string", "description": "单条写库 SQL 语句"}},
                    "required": ["sql"],
                },
                risk_level=RiskLevel.HIGH,
            ),
            self.execute_mutating,
        )

    def close(self) -> None:
        with self._write_lock:
            self._anchor_conn.close()
