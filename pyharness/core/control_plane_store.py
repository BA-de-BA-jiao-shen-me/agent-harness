from __future__ import annotations

import asyncio
import inspect
import json
import logging
import sqlite3
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class ControlPlaneStore(ABC):
    """
    Unified persistent control-plane state seam for runtime policies, topic rules,
    skill lifecycle overrides, dynamic MCP server catalogs, and credential target metadata.
    """

    @abstractmethod
    async def upsert(self, namespace: str, key: str, payload: dict[str, Any]) -> None:
        raise NotImplementedError

    @abstractmethod
    async def delete(self, namespace: str, key: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def get(self, namespace: str, key: str) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    async def list_namespace(self, namespace: str) -> dict[str, dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        raise NotImplementedError

    @abstractmethod
    async def aclose(self) -> None:
        raise NotImplementedError


class SQLiteControlPlaneStore(ControlPlaneStore):
    """
    WAL-hardened SQLite control-plane state store supporting `":memory:"` or file paths,
    atomic transactional mutations protected by `threading.RLock`, non-blocking async
    wrappers via `asyncio.to_thread`, and best-effort `coordination` Pub/Sub propagation.
    """

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        *,
        coordination: Any | None = None,
    ) -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._coordination = coordination
        self._conn: sqlite3.Connection | None = sqlite3.connect(
            self._db_path, check_same_thread=False
        )
        self._conn.row_factory = sqlite3.Row
        self._configure_pragmas()
        self._init_schema()

    def _configure_pragmas(self) -> None:
        if self._conn is None or self._db_path == ":memory:":
            return
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA busy_timeout=5000;")

    def _init_schema(self) -> None:
        with self._lock:
            if self._conn is None:
                return
            with self._conn:
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS harness_control_plane_state (
                        namespace TEXT NOT NULL,
                        item_key TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        updated_at_ms INTEGER NOT NULL,
                        PRIMARY KEY (namespace, item_key)
                    )
                    """
                )

    @staticmethod
    def _validate_namespace_key(namespace: str, key: str | None = None) -> tuple[str, str]:
        clean_ns = (namespace or "").strip()
        if not clean_ns:
            raise ValueError("ControlPlaneStore namespace must be a non-empty string.")
        if key is None:
            return clean_ns, ""
        clean_key = (key or "").strip()
        if not clean_key:
            raise ValueError("ControlPlaneStore key must be a non-empty string.")
        return clean_ns, clean_key

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("SQLiteControlPlaneStore is closed.")
        return self._conn

    def _upsert_sync(self, namespace: str, key: str, payload: dict[str, Any]) -> None:
        clean_ns, clean_key = self._validate_namespace_key(namespace, key)
        payload_json = json.dumps(dict(payload), ensure_ascii=False, sort_keys=True)
        now_ms = int(time.time() * 1000)
        with self._lock:
            conn = self._require_conn()
            with conn:
                conn.execute(
                    """
                    INSERT INTO harness_control_plane_state
                        (namespace, item_key, payload_json, updated_at_ms)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(namespace, item_key) DO UPDATE SET
                        payload_json = excluded.payload_json,
                        updated_at_ms = excluded.updated_at_ms
                    """,
                    (clean_ns, clean_key, payload_json, now_ms),
                )

    def upsert_sync(self, namespace: str, key: str, payload: dict[str, Any]) -> None:
        self._upsert_sync(namespace, key, payload)

    def _delete_sync(self, namespace: str, key: str) -> bool:
        clean_ns, clean_key = self._validate_namespace_key(namespace, key)
        with self._lock:
            conn = self._require_conn()
            with conn:
                cur = conn.execute(
                    """
                    DELETE FROM harness_control_plane_state
                    WHERE namespace = ? AND item_key = ?
                    """,
                    (clean_ns, clean_key),
                )
                return (cur.rowcount or 0) > 0

    def delete_sync(self, namespace: str, key: str) -> bool:
        return self._delete_sync(namespace, key)

    def _get_sync(self, namespace: str, key: str) -> dict[str, Any] | None:
        clean_ns, clean_key = self._validate_namespace_key(namespace, key)
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                """
                SELECT payload_json
                FROM harness_control_plane_state
                WHERE namespace = ? AND item_key = ?
                """,
                (clean_ns, clean_key),
            ).fetchone()
            if row is None:
                return None
            return dict(json.loads(row["payload_json"]))

    def get_sync(self, namespace: str, key: str) -> dict[str, Any] | None:
        return self._get_sync(namespace, key)

    def _list_namespace_sync(self, namespace: str) -> dict[str, dict[str, Any]]:
        clean_ns, _ = self._validate_namespace_key(namespace)
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                """
                SELECT item_key, payload_json
                FROM harness_control_plane_state
                WHERE namespace = ?
                ORDER BY item_key ASC
                """,
                (clean_ns,),
            ).fetchall()
            return {
                str(row["item_key"]): dict(json.loads(row["payload_json"]))
                for row in rows
            }

    def list_namespace_sync(self, namespace: str) -> dict[str, dict[str, Any]]:
        return self._list_namespace_sync(namespace)

    async def _notify_coordination(
        self,
        *,
        action: str,
        namespace: str,
        key: str,
        payload: dict[str, Any] | None,
    ) -> None:
        coord = self._coordination
        if coord is None:
            return
        fn = getattr(coord, "publish_control_plane_event", None)
        if not callable(fn):
            return
        event_dict: dict[str, Any] = {
            "namespace": namespace,
            "action": action,
            "key": key,
            "item_key": key,
            "payload": dict(payload) if payload is not None else None,
            "timestamp_ms": int(time.time() * 1000),
        }
        try:
            sig = inspect.signature(fn)
            params = [
                p
                for p in sig.parameters.values()
                if p.kind
                in (
                    inspect.Parameter.POSITIONAL_ONLY,
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                    inspect.Parameter.KEYWORD_ONLY,
                )
            ]
            param_names = [p.name for p in params]
            has_var_kw = any(
                p.kind == inspect.Parameter.VAR_KEYWORD
                for p in sig.parameters.values()
            )
            if has_var_kw or {"namespace", "action", "key"}.issubset(param_names):
                kw: dict[str, Any] = {
                    "namespace": namespace,
                    "action": action,
                    "key": key,
                }
                if has_var_kw or "payload" in param_names:
                    kw["payload"] = event_dict["payload"]
                res = fn(**kw)
            elif len(params) == 1:
                res = fn(event_dict)
            elif len(params) == 2 and param_names[0] in ("namespace", "channel", "topic"):
                res = fn(namespace, event_dict)
            else:
                res = fn(event_dict)
            if inspect.isawaitable(res):
                await res
        except Exception as exc:
            logger.warning(
                "ControlPlaneStore failed to publish coordination event (%s %s/%s): %s",
                action,
                namespace,
                key,
                exc,
            )

    async def upsert(self, namespace: str, key: str, payload: dict[str, Any]) -> None:
        clean_ns, clean_key = self._validate_namespace_key(namespace, key)
        await asyncio.to_thread(self._upsert_sync, clean_ns, clean_key, payload)
        await self._notify_coordination(
            action="upsert",
            namespace=clean_ns,
            key=clean_key,
            payload=payload,
        )

    async def delete(self, namespace: str, key: str) -> bool:
        clean_ns, clean_key = self._validate_namespace_key(namespace, key)
        deleted = await asyncio.to_thread(self._delete_sync, clean_ns, clean_key)
        if deleted:
            await self._notify_coordination(
                action="delete",
                namespace=clean_ns,
                key=clean_key,
                payload=None,
            )
        return deleted

    async def get(self, namespace: str, key: str) -> dict[str, Any] | None:
        return await asyncio.to_thread(self._get_sync, namespace, key)

    async def list_namespace(self, namespace: str) -> dict[str, dict[str, Any]]:
        return await asyncio.to_thread(self._list_namespace_sync, namespace)

    def close(self) -> None:
        with self._lock:
            conn = self._conn
            self._conn = None
            if conn is not None:
                conn.close()

    async def aclose(self) -> None:
        await asyncio.to_thread(self.close)


__all__ = ["ControlPlaneStore", "SQLiteControlPlaneStore"]
