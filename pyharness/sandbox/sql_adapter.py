from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlparse

from pyharness.sandbox.sql_lexer import analyze_sql, strip_comments_and_literals

_FORBIDDEN_SQL_KEYWORDS: frozenset[str] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "CREATE",
        "REPLACE",
        "TRUNCATE",
        "GRANT",
        "REVOKE",
        "COPY",
        "CALL",
        "DO",
        "LOCK",
        "MERGE",
        "VACUUM",
        "COMMIT",
        "ROLLBACK",
        "SAVEPOINT",
        "SET",
        "LOAD",
        "EXEC",
        "EXECUTE",
        "OUTFILE",
        "DUMPFILE",
    }
)

_INTO_OUTFILE_RE = re.compile(r"\bINTO\s+(?:OUTFILE|DUMPFILE)\b", re.IGNORECASE)


def _strip_literals_and_comments(sql: str) -> str:
    return strip_comments_and_literals(sql, preserve_literals=False)


def _validate_readonly_query(sql: str) -> str:
    analysis = analyze_sql(sql)
    if analysis.statement_count == 0:
        raise ValueError("SQL query cannot be empty.")
    if analysis.statement_count != 1:
        raise PermissionError("Multi-statement SQL is blocked on ExternalReadOnlySQLAdapter.")
    if analysis.first_keyword not in {"SELECT", "WITH"}:
        raise PermissionError("Only SELECT / WITH read-only queries are permitted.")
    if _INTO_OUTFILE_RE.search(analysis.stripped_sql):
        raise PermissionError(
            "Forbidden SQL clause 'INTO OUTFILE/DUMPFILE' in read-only warehouse adapter."
        )
    forbidden = analysis.keywords & _FORBIDDEN_SQL_KEYWORDS
    if forbidden:
        raise PermissionError(
            f"Forbidden SQL keyword in read-only warehouse adapter: {sorted(forbidden)[0]}"
        )
    return sql.strip().rstrip(";").strip()


def _detect_dialect(dsn: str, explicit_dialect: str | None) -> str:
    if explicit_dialect:
        norm = explicit_dialect.strip().lower()
        if norm in ("postgres", "postgresql", "pg"):
            return "postgresql"
        if norm == "mariadb":
            return "mariadb"
        if norm == "mysql":
            return "mysql"
        raise ValueError(
            f"Unsupported SQL dialect '{explicit_dialect}'. Supported: postgresql, mysql, mariadb."
        )

    scheme = urlparse(dsn).scheme.lower().split("+")[0]
    if scheme in ("postgres", "postgresql"):
        return "postgresql"
    if scheme == "mariadb":
        return "mariadb"
    if scheme == "mysql":
        return "mysql"
    raise ValueError(
        f"Cannot infer SQL dialect from DSN scheme '{scheme}'. "
        "Use a postgresql://, mysql://, or mariadb:// DSN or pass `dialect=` explicitly."
    )


def _redact_dsn(dsn: str) -> str:
    parsed = urlparse(dsn)
    if not parsed.password:
        return dsn
    host = parsed.hostname or ""
    if parsed.port:
        host = f"{host}:{parsed.port}"
    userinfo = f"{parsed.username}:***" if parsed.username else "***"
    return parsed._replace(netloc=f"{userinfo}@{host}").geturl()


def _parse_mysql_ssl_params(query: dict[str, list[str]]) -> dict[str, Any] | None:
    """Parse common MySQL/MariaDB TLS query params into a PyMySQL `ssl` dict."""
    ssl_ca = (query.get("ssl_ca") or query.get("ssl-ca") or [None])[0]
    ssl_cert = (query.get("ssl_cert") or query.get("ssl-cert") or [None])[0]
    ssl_key = (query.get("ssl_key") or query.get("ssl-key") or [None])[0]
    ssl_mode = (query.get("ssl_mode") or query.get("ssl-mode") or query.get("ssl") or [""])[0].strip().lower()
    ssl_verify_identity = (
        query.get("ssl_verify_identity") or query.get("ssl_check_hostname") or [""]
    )[0].strip().lower()

    if ssl_mode in {"disabled", "false", "0", "off", "none"} and not (ssl_ca or ssl_cert or ssl_key):
        return None

    ssl_cfg: dict[str, Any] = {}
    if ssl_ca:
        ssl_cfg["ca"] = ssl_ca
    if ssl_cert:
        ssl_cfg["cert"] = ssl_cert
    if ssl_key:
        ssl_cfg["key"] = ssl_key

    if ssl_mode in {"verify_identity", "verify-identity"} or ssl_verify_identity in {"1", "true", "yes"}:
        ssl_cfg["check_hostname"] = True
    elif ssl_mode in {"required", "verify_ca", "verify-ca", "true", "1", "yes", "preferred"}:
        ssl_cfg.setdefault("check_hostname", False)

    return ssl_cfg if (ssl_cfg or ssl_mode in {"required", "true", "1", "yes", "verify_ca", "verify_identity"}) else None


class SQLBackendAdapter(ABC):
    """
    Pluggable SQL Engine Seam decoupling `SQLSandbox` tools from the underlying database engine
    (local kernel-authorizer SQLite vs. external enterprise PostgreSQL/MySQL/MariaDB read replicas).
    """

    @property
    @abstractmethod
    def adapter_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def inspect_schema(self) -> dict[str, list[dict[str, Any]]]:
        raise NotImplementedError

    @abstractmethod
    def execute_readonly(
        self,
        sql: str,
        max_rows: int = 100,
        timeout_seconds: float = 3.0,
    ) -> tuple[list[dict[str, Any]], bool]:
        raise NotImplementedError

    @abstractmethod
    def execute_mutating(self, sql: str) -> int:
        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        raise NotImplementedError


class ExternalReadOnlySQLAdapter(SQLBackendAdapter):
    """
    Production adapter seam for enterprise read-only PostgreSQL / MySQL / MariaDB warehouse replicas.

    Security & reliability controls:
    1. Dialect-aware single-pass SQL lexical validation (single SELECT/WITH statement only,
       strict keyword deny-list including COMMIT/ROLLBACK/SAVEPOINT/SET/DO/CALL/COPY/LOAD/INTO OUTFILE).
    2. Engine-enforced session & transaction read-only mode (`SET TRANSACTION READ ONLY` +
       `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY` + `SET SESSION statement_timeout`
       for PostgreSQL; `SET SESSION max_execution_time` for MySQL; `SET SESSION max_statement_time`
       in seconds for MariaDB).
    3. Server-side derived-table row cap (`SELECT * FROM (...) AS _pyharness_q LIMIT N+1`) so rows
       are bounded BEFORE client driver buffering, plus `cursor.fetchmany(max_rows + 1)`.
    4. Fail-closed if disabling `autocommit` raises, and unconditional rollback in `finally`.
    5. Masked credentials in `dsn` property, `redacted_dsn`, and `__repr__`.
    6. Unconditional rejection of `execute_mutating()` with `PermissionError`.
    """

    def __init__(
        self,
        dsn: str,
        *,
        dialect: str | None = None,
        schema_name: str | None = None,
        connect_timeout_seconds: float = 5.0,
        connection_factory: Callable[[], Any] | None = None,
    ) -> None:
        if not dsn.strip():
            raise ValueError("ExternalReadOnlySQLAdapter requires a non-empty DSN.")
        self._dsn = dsn.strip()
        self.dialect = _detect_dialect(self._dsn, dialect)
        self.schema_name = schema_name or ("public" if self.dialect == "postgresql" else None)
        self.connect_timeout_seconds = max(1.0, float(connect_timeout_seconds))
        self._connection_factory = connection_factory

    @property
    def adapter_name(self) -> str:
        return f"external-readonly-{self.dialect}"

    @property
    def dsn(self) -> str:
        """Return redacted DSN so credentials are never leaked via attribute access."""
        return self.redacted_dsn

    @property
    def redacted_dsn(self) -> str:
        return _redact_dsn(self._dsn)

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(dialect={self.dialect!r}, "
            f"dsn={self.redacted_dsn!r}, schema_name={self.schema_name!r})"
        )

    def _open_connection(self) -> Any:
        if self._connection_factory is not None:
            return self._connection_factory()

        timeout_sec = int(max(1, round(self.connect_timeout_seconds)))
        if self.dialect == "postgresql":
            try:
                import psycopg  # type: ignore[import-not-found]

                return psycopg.connect(self._dsn, connect_timeout=timeout_sec, autocommit=False)
            except ImportError:
                pass
            try:
                import psycopg2  # type: ignore[import-not-found]

                conn = psycopg2.connect(self._dsn, connect_timeout=timeout_sec)
                conn.autocommit = False
                return conn
            except ImportError as exc:
                raise RuntimeError(
                    "ExternalReadOnlySQLAdapter(postgresql) requires 'psycopg' or 'psycopg2' "
                    "(`pip install psycopg[binary]`)."
                ) from exc

        # MySQL / MariaDB via PyMySQL
        try:
            import pymysql  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "ExternalReadOnlySQLAdapter(mysql/mariadb) requires 'pymysql' (`pip install pymysql`)."
            ) from exc

        parsed = urlparse(self._dsn)
        query = parse_qs(parsed.query)
        charset = query.get("charset", ["utf8mb4"])[0]
        db_name = unquote(parsed.path.lstrip("/")) or None

        def _parse_timeout_param(key: str, default: int) -> int:
            raw = query.get(key, [None])[0]
            if raw is None:
                return default
            try:
                return max(1, int(float(raw)))
            except ValueError:
                return default

        read_timeout = _parse_timeout_param("read_timeout", timeout_sec)
        write_timeout = _parse_timeout_param("write_timeout", timeout_sec)

        connect_kwargs: dict[str, Any] = {
            "host": parsed.hostname or "localhost",
            "port": parsed.port or 3306,
            "user": unquote(parsed.username or ""),
            "password": unquote(parsed.password or ""),
            "database": db_name,
            "charset": charset,
            "connect_timeout": timeout_sec,
            "read_timeout": read_timeout,
            "write_timeout": write_timeout,
            "autocommit": False,
        }
        ssl_params = _parse_mysql_ssl_params(query)
        if ssl_params is not None:
            connect_kwargs["ssl"] = ssl_params

        return pymysql.connect(**connect_kwargs)

    @staticmethod
    def _enforce_no_autocommit(conn: Any) -> None:
        if hasattr(conn, "autocommit"):
            try:
                conn.autocommit = False
            except Exception as exc:
                raise PermissionError(
                    f"Failed to disable autocommit on read-only SQL connection (fail-closed): {exc}"
                ) from exc

    def _is_mariadb_connection(self, cursor: Any, conn: Any | None = None) -> bool:
        if "mariadb" in self.dialect.lower():
            return True
        target_conn = conn if conn is not None else getattr(cursor, "connection", None)
        version = getattr(target_conn, "server_version", "") or ""
        return "mariadb" in str(version).lower()

    def _configure_readonly_session(
        self,
        cursor: Any,
        timeout_seconds: float,
        conn: Any | None = None,
    ) -> None:
        timeout_ms = max(1, int(timeout_seconds * 1000))
        if self.dialect == "postgresql":
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
            cursor.execute(f"SET SESSION statement_timeout = {timeout_ms}")
        else:
            cursor.execute("SET SESSION TRANSACTION READ ONLY")
            if self._is_mariadb_connection(cursor, conn=conn):
                timeout_sec = round(max(0.001, float(timeout_seconds)), 3)
                cursor.execute(f"SET SESSION max_statement_time = {timeout_sec}")
            else:
                cursor.execute(f"SET SESSION max_execution_time = {timeout_ms}")
            cursor.execute("START TRANSACTION READ ONLY")

    @staticmethod
    def _rows_to_dicts(cursor: Any, raw_rows: list[Any]) -> list[dict[str, Any]]:
        if not raw_rows:
            return []
        if isinstance(raw_rows[0], Mapping):
            return [dict(r) for r in raw_rows]
        col_names = [col[0] for col in (cursor.description or ())]
        return [dict(zip(col_names, row)) for row in raw_rows]

    def inspect_schema(self) -> dict[str, list[dict[str, Any]]]:
        conn = self._open_connection()
        try:
            self._enforce_no_autocommit(conn)
            cur = conn.cursor()
            try:
                self._configure_readonly_session(
                    cur, timeout_seconds=self.connect_timeout_seconds, conn=conn
                )
                if self.dialect == "postgresql":
                    target_schema = self.schema_name or "public"
                    cur.execute(
                        """
                        SELECT
                            c.table_name,
                            c.column_name,
                            c.data_type,
                            EXISTS (
                                SELECT 1
                                FROM information_schema.table_constraints tc
                                JOIN information_schema.key_column_usage kcu
                                  ON tc.constraint_name = kcu.constraint_name
                                 AND tc.table_schema = kcu.table_schema
                                WHERE tc.constraint_type = 'PRIMARY KEY'
                                  AND tc.table_schema = c.table_schema
                                  AND tc.table_name = c.table_name
                                  AND kcu.column_name = c.column_name
                            ) AS is_pk
                        FROM information_schema.columns c
                        WHERE c.table_schema = %s
                        ORDER BY c.table_name, c.ordinal_position
                        """,
                        (target_schema,),
                    )
                else:
                    if self.schema_name:
                        cur.execute(
                            """
                            SELECT
                                table_name,
                                column_name,
                                data_type,
                                (column_key = 'PRI') AS is_pk
                            FROM information_schema.columns
                            WHERE table_schema = %s
                            ORDER BY table_name, ordinal_position
                            """,
                            (self.schema_name,),
                        )
                    else:
                        cur.execute(
                            """
                            SELECT
                                table_name,
                                column_name,
                                data_type,
                                (column_key = 'PRI') AS is_pk
                            FROM information_schema.columns
                            WHERE table_schema = DATABASE()
                            ORDER BY table_name, ordinal_position
                            """
                        )
                rows = self._rows_to_dicts(cur, cur.fetchall())
            finally:
                cur.close()
        finally:
            try:
                conn.rollback()
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass

        schema_desc: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            tname = str(row.get("table_name") or row.get("TABLE_NAME") or "")
            cname = str(row.get("column_name") or row.get("COLUMN_NAME") or "")
            dtype = str(row.get("data_type") or row.get("DATA_TYPE") or "")
            is_pk = bool(row.get("is_pk") or row.get("IS_PK") or False)
            if not tname:
                continue
            schema_desc.setdefault(tname, []).append(
                {"column": cname, "type": dtype, "pk": is_pk}
            )
        return schema_desc

    def execute_readonly(
        self,
        sql: str,
        max_rows: int = 100,
        timeout_seconds: float = 3.0,
    ) -> tuple[list[dict[str, Any]], bool]:
        cleaned = _validate_readonly_query(sql)
        row_cap = max(1, int(max_rows))
        wrapped_sql = f"SELECT * FROM ({cleaned}\n) AS _pyharness_q LIMIT {row_cap + 1}"
        conn = self._open_connection()
        try:
            self._enforce_no_autocommit(conn)
            cur = conn.cursor()
            try:
                self._configure_readonly_session(
                    cur, timeout_seconds=timeout_seconds, conn=conn
                )
                cur.execute(wrapped_sql)
                fetched = cur.fetchmany(row_cap + 1)
                truncated = len(fetched) > row_cap
                rows = self._rows_to_dicts(cur, fetched[:row_cap])
                return rows, truncated
            finally:
                cur.close()
        finally:
            try:
                conn.rollback()
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass

    def execute_mutating(self, sql: str) -> int:
        raise PermissionError(
            f"{self.adapter_name} forbids mutating SQL statements on read-only replicas."
        )

    def close(self) -> None:
        return None
