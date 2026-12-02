from __future__ import annotations

import asyncio
import json
import math
import time
import urllib.parse
import uuid
from abc import ABC, abstractmethod
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Awaitable, Callable

from pyharness.runtime.schemas import HarnessEvent, Message

_VALID_STEERING_KINDS: frozenset[str] = frozenset({"steer", "followup"})
_USAGE_TTL_SECONDS = 86400 * 35


def _escape_key_part(part: str) -> str:
    return urllib.parse.quote(str(part), safe="")


def _decode_redis_str(val: Any) -> str:
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return str(val)


def _normalize_usage_hash(
    raw_hash: dict[Any, Any],
    *,
    date_str: str = "",
    tenant_id: str = "",
    user_id: str = "",
) -> dict[str, Any]:
    decoded = {_decode_redis_str(k): _decode_redis_str(v) for k, v in raw_hash.items()}
    prompt = int(float(decoded.get("prompt_tokens", 0)))
    completion = int(float(decoded.get("completion_tokens", 0)))
    tokens = int(float(decoded.get("tokens", prompt + completion)))
    cost = round(float(decoded.get("cost_usd", 0.0)), 6)
    return {
        "date": decoded.get("date", date_str),
        "tenant_id": decoded.get("tenant_id", tenant_id),
        "department": decoded.get("department", "default"),
        "user_id": decoded.get("user_id", user_id),
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "tokens": tokens,
        "cost_usd": cost,
    }


class CoordinationBackend(ABC):
    """
    Pluggable Distributed State & Pub/Sub Seam (inspired by DSH sessionPersistence & control-plane bus).

    Responsibilities:
    1. Persist multi-turn `Message` histories across API workers and restarts (with TTL).
    2. Enforce distributed per-session turn mutual exclusion (`session_lock`).
    3. Coordinate cross-worker Human-in-the-Loop approvals (`ApprovalBroker`) with SoD metadata.
    4. Broadcast cross-worker session cancellation and live SSE events (`publish_event`/`subscribe_events`).
    5. Track per-user RPM sliding windows and daily departmental token/cost FinOps quotas.
    """

    @property
    @abstractmethod
    def backend_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    async def get_session_history(self, session_id: str) -> list[Message] | None:
        raise NotImplementedError

    @abstractmethod
    async def save_session_history(
        self,
        session_id: str,
        messages: list[Message],
        ttl_seconds: int = 86400,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    @asynccontextmanager
    async def session_lock(self, session_id: str, ttl_seconds: int = 300) -> AsyncIterator[bool]:
        yield False

    @abstractmethod
    async def register_pending_approval(
        self,
        approval_id: str,
        payload: dict[str, Any],
        ttl_seconds: int = 180,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def get_pending_approval(self, approval_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    async def list_pending_approvals(
        self,
        session_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    async def resolve_approval(self, approval_id: str, decision: dict[str, Any]) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def wait_for_approval(
        self,
        approval_id: str,
        timeout_seconds: float,
        cancellation_wait: Callable[[], Awaitable[None]],
    ) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    async def remove_pending_approval(self, approval_id: str) -> None:
        raise NotImplementedError

    @abstractmethod
    async def register_active_session(self, session_id: str, ttl_seconds: int = 300) -> None:
        raise NotImplementedError

    @abstractmethod
    async def unregister_active_session(self, session_id: str) -> None:
        raise NotImplementedError

    @abstractmethod
    async def is_session_active(self, session_id: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def publish_cancel(self, session_id: str, reason: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def wait_for_cancel(self, session_id: str) -> str:
        raise NotImplementedError

    @abstractmethod
    async def publish_event(self, session_id: str, event: HarnessEvent) -> None:
        raise NotImplementedError

    @abstractmethod
    async def subscribe_events(self, session_id: str) -> AsyncIterator[HarnessEvent]:
        if False:  # pragma: no cover - abstract async generator stub
            yield  # type: ignore[misc]
        raise NotImplementedError

    @abstractmethod
    async def check_rate_limit(
        self,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        raise NotImplementedError

    @abstractmethod
    async def get_daily_usage(
        self,
        date_str: str,
        tenant_id: str,
        user_id: str,
    ) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    async def record_daily_usage(
        self,
        date_str: str,
        tenant_id: str,
        department: str,
        user_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def list_usage_summary(
        self,
        date_str: str,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    async def aclose(self) -> None:
        raise NotImplementedError

    # -----------------------------------------------------------------------
    # Cross-Pod Control-Plane Extensions (concrete defaults for compatibility)
    # -----------------------------------------------------------------------

    async def register_pending_question(
        self,
        question_id: str,
        payload: dict[str, Any],
        ttl_seconds: int = 180,
    ) -> None:
        return None

    async def get_pending_question(self, question_id: str) -> dict[str, Any] | None:
        return None

    async def list_pending_questions(
        self,
        session_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        return []

    async def resolve_question(self, question_id: str, answer: dict[str, Any]) -> bool:
        return False

    async def wait_for_question(
        self,
        question_id: str,
        timeout_seconds: float,
        cancellation_wait: Callable[[], Awaitable[None]] | None = None,
    ) -> dict[str, Any] | None:
        return None

    async def remove_pending_question(self, question_id: str) -> None:
        return None

    async def enqueue_steering(
        self,
        session_id: str,
        kind: str,
        payload: dict[str, Any],
        ttl_seconds: int = 1800,
        *,
        max_size: int | None = None,
    ) -> None:
        return None

    async def drain_steering(
        self,
        session_id: str,
        kind: str,
        *,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        return []

    async def peek_steering_counts(self, session_id: str) -> dict[str, int]:
        return {"steer": 0, "followup": 0}

    async def clear_steering(self, session_id: str) -> None:
        return None

    async def acquire_admission_slot(
        self,
        session_id: str,
        tenant_id: str = "default",
        *,
        max_global: int = 64,
        max_tenant: int = 16,
        ttl_seconds: int = 300,
    ) -> tuple[bool, str]:
        return True, ""

    async def release_admission_slot(
        self,
        session_id: str,
        tenant_id: str = "default",
    ) -> None:
        return None

    async def revoke_jti(self, jti: str, ttl_seconds: int = 86400 * 7) -> None:
        return None

    async def is_jti_revoked(self, jti: str) -> bool:
        return False

    async def publish_control_plane_event(
        self,
        topic: str,
        payload: dict[str, Any],
    ) -> int:
        return 0

    async def subscribe_control_plane_events(
        self,
        topic: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        if False:  # pragma: no cover - default empty async generator
            yield {}


class InMemoryCoordinationBackend(CoordinationBackend):
    """
    Bounded, TTL-aware in-process coordination backend for zero-daemon local execution and CI tests.
    """

    def __init__(
        self,
        max_sessions: int = 1024,
        *,
        max_rate_keys: int = 4096,
        max_usage_entries: int = 10_000,
        max_revoked_jtis: int = 10_000,
    ) -> None:
        self.max_sessions = max_sessions
        self.max_rate_keys = max(64, int(max_rate_keys))
        self.max_usage_entries = max(64, int(max_usage_entries))
        self.max_revoked_jtis = max(64, int(max_revoked_jtis))

        self._histories: OrderedDict[str, tuple[float, list[dict[str, Any]]]] = OrderedDict()
        self._active_locks: set[str] = set()
        self._lock_guard = asyncio.Lock()

        self._pending_approvals: dict[str, tuple[float, dict[str, Any]]] = {}
        self._approval_waiters: dict[str, list[asyncio.Future[dict[str, Any]]]] = {}
        self._resolved_decisions: dict[str, tuple[float, dict[str, Any]]] = {}

        self._pending_questions: dict[str, tuple[float, dict[str, Any]]] = {}
        self._question_waiters: dict[str, list[asyncio.Future[dict[str, Any]]]] = {}
        self._resolved_questions: dict[str, tuple[float, dict[str, Any]]] = {}

        self._steering_queues: dict[tuple[str, str], tuple[float, deque[dict[str, Any]]]] = {}

        self._admission_lock = asyncio.Lock()
        self._admission_slots: dict[tuple[str, str], list[float]] = {}

        self._revoked_jtis: dict[str, float] = {}
        self._control_plane_subs: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}

        self._active_sessions: dict[str, float] = {}
        self._cancel_waiters: dict[str, list[asyncio.Future[str]]] = {}
        self._cancel_reasons: dict[str, tuple[float, str]] = {}

        self._event_subs: dict[str, list[asyncio.Queue[HarnessEvent]]] = {}
        self._rate_windows: OrderedDict[str, deque[float]] = OrderedDict()
        self._daily_usage: dict[tuple[str, str, str], dict[str, Any]] = {}

    @property
    def backend_name(self) -> str:
        return "memory"

    def _prune_histories(self) -> None:
        now = time.monotonic()
        expired = [k for k, (exp, _) in self._histories.items() if exp <= now]
        for k in expired:
            self._histories.pop(k, None)
        while len(self._histories) > self.max_sessions:
            self._histories.popitem(last=False)

    async def get_session_history(self, session_id: str) -> list[Message] | None:
        self._prune_histories()
        entry = self._histories.get(session_id)
        if entry is None:
            return None
        exp, raw = entry
        if exp <= time.monotonic():
            self._histories.pop(session_id, None)
            return None
        self._histories.move_to_end(session_id)
        return [Message.model_validate(item) for item in raw]

    async def save_session_history(
        self,
        session_id: str,
        messages: list[Message],
        ttl_seconds: int = 86400,
    ) -> None:
        self._prune_histories()
        serialized = [m.model_dump() for m in messages]
        self._histories[session_id] = (time.monotonic() + ttl_seconds, serialized)
        self._histories.move_to_end(session_id)

    @asynccontextmanager
    async def session_lock(self, session_id: str, ttl_seconds: int = 300) -> AsyncIterator[bool]:
        async with self._lock_guard:
            if session_id in self._active_locks:
                acquired = False
            else:
                self._active_locks.add(session_id)
                acquired = True
        try:
            yield acquired
        finally:
            if acquired:
                async with self._lock_guard:
                    self._active_locks.discard(session_id)

    async def register_pending_approval(
        self,
        approval_id: str,
        payload: dict[str, Any],
        ttl_seconds: int = 180,
    ) -> None:
        self._pending_approvals[approval_id] = (time.monotonic() + ttl_seconds, dict(payload))

    async def get_pending_approval(self, approval_id: str) -> dict[str, Any] | None:
        entry = self._pending_approvals.get(approval_id)
        if entry is None:
            return None
        exp, data = entry
        if exp <= time.monotonic():
            self._pending_approvals.pop(approval_id, None)
            return None
        return dict(data)

    async def list_pending_approvals(
        self,
        session_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        now = time.monotonic()
        out: list[dict[str, Any]] = []
        for aid, (exp, data) in list(self._pending_approvals.items()):
            if exp <= now:
                self._pending_approvals.pop(aid, None)
                continue
            if session_id is not None and data.get("session_id") != session_id:
                continue
            if tenant_id is not None and data.get("tenant_id", "default") != tenant_id:
                continue
            out.append(dict(data))
        return out

    async def resolve_approval(self, approval_id: str, decision: dict[str, Any]) -> bool:
        existed = approval_id in self._pending_approvals
        self._pending_approvals.pop(approval_id, None)
        if not existed and approval_id not in self._approval_waiters:
            return False
        self._resolved_decisions[approval_id] = (time.monotonic() + 60.0, dict(decision))
        for fut in self._approval_waiters.pop(approval_id, []):
            if not fut.done():
                fut.set_result(dict(decision))
        return True

    async def wait_for_approval(
        self,
        approval_id: str,
        timeout_seconds: float,
        cancellation_wait: Callable[[], Awaitable[None]],
    ) -> dict[str, Any] | None:
        if approval_id in self._resolved_decisions:
            _, dec = self._resolved_decisions.pop(approval_id)
            return dec

        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._approval_waiters.setdefault(approval_id, []).append(fut)
        cancel_task = asyncio.create_task(cancellation_wait())
        try:
            done, _ = await asyncio.wait(
                {fut, cancel_task},
                timeout=timeout_seconds,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if cancel_task in done:
                return None
            if fut in done:
                return fut.result()
            return None
        finally:
            cancel_task.cancel()
            waiters = self._approval_waiters.get(approval_id, [])
            if fut in waiters:
                waiters.remove(fut)

    async def remove_pending_approval(self, approval_id: str) -> None:
        self._pending_approvals.pop(approval_id, None)
        self._approval_waiters.pop(approval_id, None)

    async def register_active_session(self, session_id: str, ttl_seconds: int = 300) -> None:
        self._cancel_reasons.pop(session_id, None)
        self._active_sessions[session_id] = time.monotonic() + ttl_seconds

    async def unregister_active_session(self, session_id: str) -> None:
        self._active_sessions.pop(session_id, None)
        self._cancel_reasons.pop(session_id, None)
        for fut in self._cancel_waiters.pop(session_id, []):
            if not fut.done():
                fut.cancel()

    async def is_session_active(self, session_id: str) -> bool:
        exp = self._active_sessions.get(session_id)
        if exp is None or exp <= time.monotonic():
            self._active_sessions.pop(session_id, None)
            return False
        return True

    async def publish_cancel(self, session_id: str, reason: str) -> bool:
        if not await self.is_session_active(session_id):
            return False
        self._cancel_reasons[session_id] = (time.monotonic() + 60.0, reason)
        for fut in self._cancel_waiters.pop(session_id, []):
            if not fut.done():
                fut.set_result(reason)
        return True

    async def wait_for_cancel(self, session_id: str) -> str:
        if session_id in self._cancel_reasons:
            return self._cancel_reasons[session_id][1]
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[str] = loop.create_future()
        self._cancel_waiters.setdefault(session_id, []).append(fut)
        return await fut

    async def publish_event(self, session_id: str, event: HarnessEvent) -> None:
        for q in list(self._event_subs.get(session_id, [])):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    async def subscribe_events(self, session_id: str) -> AsyncIterator[HarnessEvent]:
        q: asyncio.Queue[HarnessEvent] = asyncio.Queue(maxsize=512)
        self._event_subs.setdefault(session_id, []).append(q)
        try:
            while True:
                evt = await q.get()
                yield evt
        finally:
            subs = self._event_subs.get(session_id, [])
            if q in subs:
                subs.remove(q)
            if not subs:
                self._event_subs.pop(session_id, None)

    def _prune_rate_windows(self, now: float, window_seconds: int) -> None:
        stale_cutoff = now - float(max(window_seconds, 60))
        empty_or_stale: list[str] = []
        for k, q in self._rate_windows.items():
            if not q or q[-1] <= stale_cutoff:
                empty_or_stale.append(k)
        for k in empty_or_stale:
            self._rate_windows.pop(k, None)
        while len(self._rate_windows) > self.max_rate_keys:
            self._rate_windows.popitem(last=False)

    def _prune_daily_usage(self) -> None:
        if len(self._daily_usage) <= self.max_usage_entries:
            return
        # Evict oldest date entries first
        overflow = len(self._daily_usage) - self.max_usage_entries
        oldest_keys = sorted(self._daily_usage.keys(), key=lambda item: item[0])[:overflow]
        for k in oldest_keys:
            self._daily_usage.pop(k, None)

    def _prune_revoked_jtis(self, now: float) -> None:
        expired = [jti for jti, exp in self._revoked_jtis.items() if exp <= now]
        for jti in expired:
            self._revoked_jtis.pop(jti, None)
        if len(self._revoked_jtis) > self.max_revoked_jtis:
            overflow = len(self._revoked_jtis) - self.max_revoked_jtis
            oldest = sorted(self._revoked_jtis.items(), key=lambda kv: kv[1])[:overflow]
            for jti, _ in oldest:
                self._revoked_jtis.pop(jti, None)

    async def check_rate_limit(
        self,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        eff_window = max(1, int(window_seconds))
        if limit <= 0:
            return False, eff_window
        now = time.monotonic()
        cutoff = now - float(eff_window)
        self._prune_rate_windows(now, eff_window)
        window = self._rate_windows.get(key)
        if window is None:
            window = deque()
            self._rate_windows[key] = window
        else:
            self._rate_windows.move_to_end(key)
        while window and window[0] <= cutoff:
            window.popleft()
        if len(window) >= limit:
            retry_after = max(1, math.ceil(window[0] + eff_window - now))
            return False, retry_after
        window.append(now)
        return True, 0

    async def get_daily_usage(
        self,
        date_str: str,
        tenant_id: str,
        user_id: str,
    ) -> dict[str, Any]:
        entry = self._daily_usage.get((date_str, tenant_id, user_id))
        if not entry:
            return {"prompt_tokens": 0, "completion_tokens": 0, "tokens": 0, "cost_usd": 0.0}
        return dict(entry)

    async def record_daily_usage(
        self,
        date_str: str,
        tenant_id: str,
        department: str,
        user_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
    ) -> None:
        key = (date_str, tenant_id, user_id)
        bucket = self._daily_usage.setdefault(
            key,
            {
                "date": date_str,
                "tenant_id": tenant_id,
                "department": department,
                "user_id": user_id,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "tokens": 0,
                "cost_usd": 0.0,
            },
        )
        bucket["department"] = department
        bucket["prompt_tokens"] += max(0, int(prompt_tokens))
        bucket["completion_tokens"] += max(0, int(completion_tokens))
        bucket["tokens"] = bucket["prompt_tokens"] + bucket["completion_tokens"]
        safe_cost = float(cost_usd) if math.isfinite(float(cost_usd)) else 0.0
        bucket["cost_usd"] = round(bucket["cost_usd"] + max(0.0, safe_cost), 6)
        self._prune_daily_usage()

    async def list_usage_summary(
        self,
        date_str: str,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for (d, tid, _uid), entry in sorted(self._daily_usage.items()):
            if d != date_str:
                continue
            if tenant_id is not None and tid != tenant_id:
                continue
            out.append(dict(entry))
        return out

    # --- Cross-Pod Interactive Questions ---

    async def register_pending_question(
        self,
        question_id: str,
        payload: dict[str, Any],
        ttl_seconds: int = 180,
    ) -> None:
        self._pending_questions[question_id] = (time.monotonic() + ttl_seconds, dict(payload))

    async def get_pending_question(self, question_id: str) -> dict[str, Any] | None:
        entry = self._pending_questions.get(question_id)
        if entry is None:
            return None
        exp, data = entry
        if exp <= time.monotonic():
            self._pending_questions.pop(question_id, None)
            return None
        return dict(data)

    async def list_pending_questions(
        self,
        session_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        now = time.monotonic()
        out: list[dict[str, Any]] = []
        for qid, (exp, data) in list(self._pending_questions.items()):
            if exp <= now:
                self._pending_questions.pop(qid, None)
                continue
            if session_id is not None and data.get("session_id") != session_id:
                continue
            if tenant_id is not None and data.get("tenant_id", "default") != tenant_id:
                continue
            out.append(dict(data))
        return out

    async def resolve_question(self, question_id: str, answer: dict[str, Any]) -> bool:
        existed = question_id in self._pending_questions
        self._pending_questions.pop(question_id, None)
        if not existed and question_id not in self._question_waiters:
            return False
        self._resolved_questions[question_id] = (time.monotonic() + 60.0, dict(answer))
        for fut in self._question_waiters.pop(question_id, []):
            if not fut.done():
                fut.set_result(dict(answer))
        return True

    async def wait_for_question(
        self,
        question_id: str,
        timeout_seconds: float,
        cancellation_wait: Callable[[], Awaitable[None]] | None = None,
    ) -> dict[str, Any] | None:
        now = time.monotonic()
        for qid, (exp, _) in list(self._resolved_questions.items()):
            if exp <= now:
                self._resolved_questions.pop(qid, None)
        if question_id in self._resolved_questions:
            _, ans = self._resolved_questions.pop(question_id)
            return ans

        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._question_waiters.setdefault(question_id, []).append(fut)
        wait_set: set[asyncio.Future[Any]] = {fut}
        cancel_task: asyncio.Task[None] | None = None
        if cancellation_wait is not None:
            cancel_task = asyncio.create_task(cancellation_wait())
            wait_set.add(cancel_task)
        try:
            done, _ = await asyncio.wait(
                wait_set,
                timeout=timeout_seconds,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if cancel_task is not None and cancel_task in done:
                return None
            if fut in done:
                return fut.result()
            return None
        finally:
            if cancel_task is not None:
                cancel_task.cancel()
            waiters = self._question_waiters.get(question_id, [])
            if fut in waiters:
                waiters.remove(fut)

    async def remove_pending_question(self, question_id: str) -> None:
        self._pending_questions.pop(question_id, None)
        self._question_waiters.pop(question_id, None)

    # --- Cross-Pod Steering & Follow-Up Queues ---

    def _prune_steering(self, now: float) -> None:
        expired = [k for k, (exp, _) in self._steering_queues.items() if exp <= now]
        for k in expired:
            self._steering_queues.pop(k, None)

    async def enqueue_steering(
        self,
        session_id: str,
        kind: str,
        payload: dict[str, Any],
        ttl_seconds: int = 1800,
        *,
        max_size: int | None = None,
    ) -> None:
        if kind not in _VALID_STEERING_KINDS:
            raise ValueError(f"Unsupported steering kind {kind!r}; expected 'steer' or 'followup'.")
        now = time.monotonic()
        self._prune_steering(now)
        key = (session_id, kind)
        entry = self._steering_queues.get(key)
        q = entry[1] if entry is not None else deque()
        q.append(dict(payload))
        if max_size is not None and max_size > 0:
            while len(q) > max_size:
                q.popleft()
        self._steering_queues[key] = (now + max(1, int(ttl_seconds)), q)

    async def drain_steering(
        self,
        session_id: str,
        kind: str,
        *,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        if kind not in _VALID_STEERING_KINDS:
            raise ValueError(f"Unsupported steering kind {kind!r}; expected 'steer' or 'followup'.")
        now = time.monotonic()
        self._prune_steering(now)
        key = (session_id, kind)
        entry = self._steering_queues.get(key)
        if entry is None:
            return []
        _, q = entry
        out: list[dict[str, Any]] = []
        if limit is None:
            while q:
                out.append(q.popleft())
        else:
            count = max(0, int(limit))
            while q and len(out) < count:
                out.append(q.popleft())
        if not q:
            self._steering_queues.pop(key, None)
        return out

    async def peek_steering_counts(self, session_id: str) -> dict[str, int]:
        now = time.monotonic()
        self._prune_steering(now)
        steer_entry = self._steering_queues.get((session_id, "steer"))
        followup_entry = self._steering_queues.get((session_id, "followup"))
        return {
            "steer": len(steer_entry[1]) if steer_entry is not None else 0,
            "followup": len(followup_entry[1]) if followup_entry is not None else 0,
        }

    async def clear_steering(self, session_id: str) -> None:
        self._steering_queues.pop((session_id, "steer"), None)
        self._steering_queues.pop((session_id, "followup"), None)

    # --- Cross-Pod Admission Slots ---

    def _prune_admission_slots(self, now: float) -> None:
        for slot_key in list(self._admission_slots.keys()):
            active = [exp for exp in self._admission_slots[slot_key] if exp > now]
            if active:
                self._admission_slots[slot_key] = active
            else:
                self._admission_slots.pop(slot_key, None)

    async def acquire_admission_slot(
        self,
        session_id: str,
        tenant_id: str = "default",
        *,
        max_global: int = 64,
        max_tenant: int = 16,
        ttl_seconds: int = 300,
    ) -> tuple[bool, str]:
        norm_tenant = tenant_id or "default"
        now = time.monotonic()
        async with self._admission_lock:
            self._prune_admission_slots(now)
            total_global = sum(len(v) for v in self._admission_slots.values())
            if total_global >= max_global:
                return (
                    False,
                    f"Global active turn limit reached ({total_global}/{max_global}).",
                )
            tenant_active = sum(
                len(v)
                for (_, tid), v in self._admission_slots.items()
                if tid == norm_tenant
            )
            if tenant_active >= max_tenant:
                return (
                    False,
                    f"Tenant '{norm_tenant}' active turn limit reached ({tenant_active}/{max_tenant}).",
                )
            self._admission_slots.setdefault((session_id, norm_tenant), []).append(
                now + max(1, int(ttl_seconds))
            )
            return True, ""

    async def release_admission_slot(
        self,
        session_id: str,
        tenant_id: str = "default",
    ) -> None:
        norm_tenant = tenant_id or "default"
        now = time.monotonic()
        async with self._admission_lock:
            self._prune_admission_slots(now)
            slot_key = (session_id, norm_tenant)
            active = self._admission_slots.get(slot_key)
            if not active:
                return
            active.pop(0)
            if not active:
                self._admission_slots.pop(slot_key, None)

    # --- Cross-Pod JWT Revocation ---

    def is_jti_revoked_sync(self, jti: str) -> bool:
        if not jti:
            return False
        now = time.monotonic()
        exp = self._revoked_jtis.get(jti)
        if exp is None:
            return False
        if exp <= now:
            self._revoked_jtis.pop(jti, None)
            return False
        return True

    async def revoke_jti(self, jti: str, ttl_seconds: int = 86400 * 7) -> None:
        if not jti:
            return
        now = time.monotonic()
        self._prune_revoked_jtis(now)
        self._revoked_jtis[jti] = now + max(1, int(ttl_seconds))

    async def is_jti_revoked(self, jti: str) -> bool:
        return self.is_jti_revoked_sync(jti)

    # --- Cross-Pod Control-Plane Event Broadcast ---

    async def publish_control_plane_event(
        self,
        topic: str,
        payload: dict[str, Any],
    ) -> int:
        envelope = {
            "topic": topic,
            "payload": dict(payload),
            "timestamp_ms": int(time.time() * 1000),
        }
        delivered = 0
        seen_queues: set[int] = set()
        for key in (topic, "*"):
            for q in list(self._control_plane_subs.get(key, [])):
                if id(q) in seen_queues:
                    continue
                seen_queues.add(id(q))
                try:
                    q.put_nowait(dict(envelope))
                    delivered += 1
                except asyncio.QueueFull:
                    pass
        return delivered

    async def subscribe_control_plane_events(
        self,
        topic: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        sub_key = topic if topic else "*"
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        self._control_plane_subs.setdefault(sub_key, []).append(q)
        try:
            while True:
                item = await q.get()
                yield item
        finally:
            subs = self._control_plane_subs.get(sub_key, [])
            if q in subs:
                subs.remove(q)
            if not subs:
                self._control_plane_subs.pop(sub_key, None)

    async def aclose(self) -> None:
        self._histories.clear()
        self._pending_approvals.clear()
        self._approval_waiters.clear()
        self._resolved_decisions.clear()
        self._pending_questions.clear()
        self._question_waiters.clear()
        self._resolved_questions.clear()
        self._steering_queues.clear()
        self._admission_slots.clear()
        self._revoked_jtis.clear()
        self._control_plane_subs.clear()
        self._active_sessions.clear()
        self._cancel_waiters.clear()
        self._cancel_reasons.clear()
        self._active_locks.clear()
        self._event_subs.clear()
        self._rate_windows.clear()
        self._daily_usage.clear()


_LUA_RELEASE_LOCK = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""

_LUA_RATE_LIMIT = """
local count = redis.call("INCR", KEYS[1])
local ttl = redis.call("TTL", KEYS[1])
if count == 1 or ttl < 0 then
    redis.call("EXPIRE", KEYS[1], tonumber(ARGV[1]))
end
return count
"""

_LUA_DRAIN_STEERING = """
local limit = tonumber(ARGV[1])
local items
if limit < 0 then
    items = redis.call("LRANGE", KEYS[1], 0, -1)
    redis.call("DEL", KEYS[1])
else
    items = redis.call("LRANGE", KEYS[1], 0, limit - 1)
    redis.call("LTRIM", KEYS[1], limit, -1)
end
return items
"""

_LUA_ACQUIRE_ADMISSION = """
local now = tonumber(ARGV[1])
local exp = tonumber(ARGV[2])
local max_global = tonumber(ARGV[3])
local max_tenant = tonumber(ARGV[4])
local member = ARGV[5]
local key_ttl = tonumber(ARGV[6])

redis.call("ZREMRANGEBYSCORE", KEYS[1], "-inf", now)
redis.call("ZREMRANGEBYSCORE", KEYS[2], "-inf", now)

local gcount = redis.call("ZCARD", KEYS[1])
if gcount >= max_global then
    return {0, gcount}
end

local tcount = redis.call("ZCARD", KEYS[2])
if tcount >= max_tenant then
    return {-1, tcount}
end

redis.call("ZADD", KEYS[1], exp, member)
redis.call("EXPIRE", KEYS[1], key_ttl)
redis.call("ZADD", KEYS[2], exp, member)
redis.call("EXPIRE", KEYS[2], key_ttl)
redis.call("RPUSH", KEYS[3], member)
redis.call("EXPIRE", KEYS[3], key_ttl)
return {1, gcount + 1}
"""

_LUA_RELEASE_ADMISSION = """
local member = redis.call("LPOP", KEYS[3])
if member then
    redis.call("ZREM", KEYS[1], member)
    redis.call("ZREM", KEYS[2], member)
    return 1
end
return 0
"""


class RedisCoordinationBackend(CoordinationBackend):
    """
    Production Distributed Redis State & Coordination Backend (`redis://...`).

    Supports multi-worker / multi-Pod deployments:
    - Session history caching with sliding TTL (`pyharness:sess:{id}:history`).
    - Atomic `SET NX EX` + Lua compare-and-delete session turn locks.
    - Cross-worker `ApprovalBroker` state & Pub/Sub resolution wakeups with SoD metadata.
    - Cross-worker `CancellationToken` propagation & live SSE `subscribe_events` Pub/Sub bridge.
    - Per-user RPM rate limiting and daily FinOps token/cost ledger.
    """

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        redis_client: Any | None = None,
        key_prefix: str = "pyharness",
        poll_interval_seconds: float = 0.05,
    ) -> None:
        self.redis_url = redis_url
        self.prefix = key_prefix
        self.poll_interval = poll_interval_seconds
        self._owns_client = redis_client is None
        if redis_client is not None:
            self._redis = redis_client
        else:
            try:
                import redis.asyncio as aioredis  # type: ignore[import-not-found]
            except ImportError as exc:
                raise RuntimeError(
                    "RedisCoordinationBackend requires the 'redis' package (`pip install redis>=5.0.0`)."
                ) from exc
            self._redis = aioredis.from_url(redis_url, decode_responses=True)

    @property
    def backend_name(self) -> str:
        return "redis"

    def _k(self, suffix: str) -> str:
        return f"{self.prefix}:{suffix}"

    async def get_session_history(self, session_id: str) -> list[Message] | None:
        raw = await self._redis.get(self._k(f"sess:{session_id}:history"))
        if not raw:
            return None
        items = json.loads(raw)
        return [Message.model_validate(item) for item in items]

    async def save_session_history(
        self,
        session_id: str,
        messages: list[Message],
        ttl_seconds: int = 86400,
    ) -> None:
        payload = json.dumps([m.model_dump() for m in messages], ensure_ascii=False)
        await self._redis.set(self._k(f"sess:{session_id}:history"), payload, ex=ttl_seconds)

    @asynccontextmanager
    async def session_lock(self, session_id: str, ttl_seconds: int = 300) -> AsyncIterator[bool]:
        lock_key = self._k(f"sess:{session_id}:lock")
        token = uuid.uuid4().hex
        acquired = bool(await self._redis.set(lock_key, token, nx=True, ex=ttl_seconds))
        try:
            yield acquired
        finally:
            if acquired:
                if hasattr(self._redis, "eval"):
                    await self._redis.eval(_LUA_RELEASE_LOCK, 1, lock_key, token)
                else:
                    cur = await self._redis.get(lock_key)
                    if cur == token:
                        await self._redis.delete(lock_key)

    async def register_pending_approval(
        self,
        approval_id: str,
        payload: dict[str, Any],
        ttl_seconds: int = 180,
    ) -> None:
        key = self._k(f"approval:pending:{approval_id}")
        await self._redis.set(key, json.dumps(payload, ensure_ascii=False), ex=ttl_seconds)
        await self._redis.sadd(self._k("approval:index"), approval_id)

    async def get_pending_approval(self, approval_id: str) -> dict[str, Any] | None:
        raw = await self._redis.get(self._k(f"approval:pending:{approval_id}"))
        if not raw:
            return None
        return json.loads(raw)

    async def list_pending_approvals(
        self,
        session_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        ids = await self._redis.smembers(self._k("approval:index"))
        out: list[dict[str, Any]] = []
        for aid in sorted(ids):
            raw = await self._redis.get(self._k(f"approval:pending:{aid}"))
            if not raw:
                await self._redis.srem(self._k("approval:index"), aid)
                continue
            item = json.loads(raw)
            if session_id is not None and item.get("session_id") != session_id:
                continue
            if tenant_id is not None and item.get("tenant_id", "default") != tenant_id:
                continue
            out.append(item)
        return out

    async def resolve_approval(self, approval_id: str, decision: dict[str, Any]) -> bool:
        pending_key = self._k(f"approval:pending:{approval_id}")
        existed = await self._redis.delete(pending_key)
        await self._redis.srem(self._k("approval:index"), approval_id)
        if not existed:
            return False
        dec_json = json.dumps(decision, ensure_ascii=False)
        await self._redis.set(self._k(f"approval:decision:{approval_id}"), dec_json, ex=120)
        await self._redis.publish(self._k(f"pubsub:approval:{approval_id}"), dec_json)
        return True

    async def wait_for_approval(
        self,
        approval_id: str,
        timeout_seconds: float,
        cancellation_wait: Callable[[], Awaitable[None]],
    ) -> dict[str, Any] | None:
        dec_key = self._k(f"approval:decision:{approval_id}")
        deadline = time.monotonic() + timeout_seconds
        cancel_task = asyncio.create_task(cancellation_wait())

        pubsub = self._redis.pubsub() if hasattr(self._redis, "pubsub") else None
        channel = self._k(f"pubsub:approval:{approval_id}")
        if pubsub is not None:
            await pubsub.subscribe(channel)

        try:
            while True:
                if cancel_task.done():
                    return None
                cached = await self._redis.get(dec_key)
                if cached:
                    await self._redis.delete(dec_key)
                    return json.loads(cached)

                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None

                wait_step = min(self.poll_interval, remaining)
                if pubsub is not None:
                    msg_task = asyncio.create_task(
                        pubsub.get_message(ignore_subscribe_messages=True, timeout=wait_step)
                    )
                    done, _ = await asyncio.wait(
                        {msg_task, cancel_task},
                        timeout=wait_step + 0.02,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if cancel_task in done:
                        msg_task.cancel()
                        return None
                    if msg_task in done:
                        msg = msg_task.result()
                        if msg and msg.get("data"):
                            raw_data = msg["data"]
                            await self._redis.delete(dec_key)
                            return json.loads(raw_data) if isinstance(raw_data, str) else raw_data
                else:
                    done, _ = await asyncio.wait({cancel_task}, timeout=wait_step)
                    if cancel_task in done:
                        return None
        finally:
            cancel_task.cancel()
            if pubsub is not None:
                await pubsub.unsubscribe(channel)
                await pubsub.aclose()

    async def remove_pending_approval(self, approval_id: str) -> None:
        await self._redis.delete(self._k(f"approval:pending:{approval_id}"))
        await self._redis.srem(self._k("approval:index"), approval_id)

    async def register_active_session(self, session_id: str, ttl_seconds: int = 300) -> None:
        await self._redis.delete(self._k(f"cancel:signal:{session_id}"))
        await self._redis.set(self._k(f"sess:{session_id}:active"), "1", ex=ttl_seconds)

    async def unregister_active_session(self, session_id: str) -> None:
        await self._redis.delete(self._k(f"sess:{session_id}:active"))
        await self._redis.delete(self._k(f"cancel:signal:{session_id}"))

    async def is_session_active(self, session_id: str) -> bool:
        val = await self._redis.get(self._k(f"sess:{session_id}:active"))
        return bool(val)

    async def publish_cancel(self, session_id: str, reason: str) -> bool:
        if not await self.is_session_active(session_id):
            return False
        await self._redis.set(self._k(f"cancel:signal:{session_id}"), reason, ex=60)
        await self._redis.publish(self._k(f"pubsub:cancel:{session_id}"), reason)
        return True

    async def wait_for_cancel(self, session_id: str) -> str:
        sig_key = self._k(f"cancel:signal:{session_id}")
        channel = self._k(f"pubsub:cancel:{session_id}")
        pubsub = self._redis.pubsub() if hasattr(self._redis, "pubsub") else None
        if pubsub is not None:
            await pubsub.subscribe(channel)
        try:
            while True:
                sig = await self._redis.get(sig_key)
                if sig:
                    return str(sig)
                if pubsub is not None:
                    msg = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=self.poll_interval
                    )
                    if msg and msg.get("data"):
                        return str(msg["data"])
                else:
                    await asyncio.sleep(self.poll_interval)
        finally:
            if pubsub is not None:
                await pubsub.unsubscribe(channel)
                await pubsub.aclose()

    async def publish_event(self, session_id: str, event: HarnessEvent) -> None:
        await self._redis.publish(
            self._k(f"pubsub:events:{session_id}"),
            event.model_dump_json(),
        )

    async def subscribe_events(self, session_id: str) -> AsyncIterator[HarnessEvent]:
        channel = self._k(f"pubsub:events:{session_id}")
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(channel)
        try:
            while True:
                msg = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=self.poll_interval
                )
                if msg and msg.get("data"):
                    raw_data = msg["data"]
                    if isinstance(raw_data, bytes):
                        raw_data = raw_data.decode("utf-8", errors="replace")
                    if isinstance(raw_data, str):
                        yield HarnessEvent.model_validate_json(raw_data)
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()

    async def check_rate_limit(
        self,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        eff_window = max(1, int(window_seconds))
        if limit <= 0:
            return False, eff_window
        bucket = int(time.time() // eff_window)
        rkey = self._k(f"rl:{key}:{bucket}")
        ttl_sec = eff_window + 5
        if hasattr(self._redis, "eval"):
            count = int(await self._redis.eval(_LUA_RATE_LIMIT, 1, rkey, ttl_sec))
        elif hasattr(self._redis, "incr"):
            count = int(await self._redis.incr(rkey))
            if hasattr(self._redis, "expire"):
                if count == 1:
                    await self._redis.expire(rkey, ttl_sec)
                elif hasattr(self._redis, "ttl"):
                    cur_ttl = int(await self._redis.ttl(rkey))
                    if cur_ttl < 0:
                        await self._redis.expire(rkey, ttl_sec)
        else:
            raw = await self._redis.get(rkey)
            count = int(raw or 0) + 1
            await self._redis.set(rkey, str(count), ex=ttl_sec)
        if count > limit:
            remaining = max(1, int((bucket + 1) * eff_window - time.time()))
            return False, remaining
        return True, 0

    @staticmethod
    def _usage_member(tenant_id: str, user_id: str) -> str:
        return f"{_escape_key_part(tenant_id)}:{_escape_key_part(user_id)}"

    async def get_daily_usage(
        self,
        date_str: str,
        tenant_id: str,
        user_id: str,
    ) -> dict[str, Any]:
        member = self._usage_member(tenant_id, user_id)
        ukey = self._k(f"usage:{date_str}:{member}")
        if hasattr(self._redis, "hgetall"):
            raw_hash = await self._redis.hgetall(ukey)
            if raw_hash:
                return _normalize_usage_hash(
                    raw_hash,
                    date_str=date_str,
                    tenant_id=tenant_id,
                    user_id=user_id,
                )
        raw = await self._redis.get(ukey)
        if raw:
            return json.loads(raw)
        # Backward-compat lookup for legacy unescaped key if tenant/user had colons
        legacy_key = self._k(f"usage:{date_str}:{tenant_id}:{user_id}")
        if legacy_key != ukey:
            legacy_raw = await self._redis.get(legacy_key)
            if legacy_raw:
                return json.loads(legacy_raw)
        return {"prompt_tokens": 0, "completion_tokens": 0, "tokens": 0, "cost_usd": 0.0}

    async def record_daily_usage(
        self,
        date_str: str,
        tenant_id: str,
        department: str,
        user_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
    ) -> None:
        p_inc = max(0, int(prompt_tokens))
        c_inc = max(0, int(completion_tokens))
        cost_inc = max(0.0, float(cost_usd)) if math.isfinite(float(cost_usd)) else 0.0
        member = self._usage_member(tenant_id, user_id)
        ukey = self._k(f"usage:{date_str}:{member}")
        idx_key = self._k(f"usage:index:{date_str}")

        if (
            hasattr(self._redis, "hincrby")
            and hasattr(self._redis, "hincrbyfloat")
            and hasattr(self._redis, "hgetall")
        ):
            await self._redis.hincrby(ukey, "prompt_tokens", p_inc)
            await self._redis.hincrby(ukey, "completion_tokens", c_inc)
            await self._redis.hincrby(ukey, "tokens", p_inc + c_inc)
            await self._redis.hincrbyfloat(ukey, "cost_usd", cost_inc)
            if hasattr(self._redis, "hset"):
                await self._redis.hset(
                    ukey,
                    mapping={
                        "date": date_str,
                        "tenant_id": tenant_id,
                        "department": department,
                        "user_id": user_id,
                    },
                )
            if hasattr(self._redis, "expire"):
                await self._redis.expire(ukey, _USAGE_TTL_SECONDS)
            await self._redis.sadd(idx_key, member)
            if hasattr(self._redis, "expire"):
                await self._redis.expire(idx_key, _USAGE_TTL_SECONDS)
            return

        # Fallback for minimal FakeRedis lacking hash commands
        cur = await self.get_daily_usage(date_str, tenant_id, user_id)
        p_tot = int(cur.get("prompt_tokens", 0)) + p_inc
        c_tot = int(cur.get("completion_tokens", 0)) + c_inc
        cost_tot = round(float(cur.get("cost_usd", 0.0)) + cost_inc, 6)
        record = {
            "date": date_str,
            "tenant_id": tenant_id,
            "department": department,
            "user_id": user_id,
            "prompt_tokens": p_tot,
            "completion_tokens": c_tot,
            "tokens": p_tot + c_tot,
            "cost_usd": cost_tot,
        }
        await self._redis.set(ukey, json.dumps(record, ensure_ascii=False), ex=_USAGE_TTL_SECONDS)
        await self._redis.sadd(idx_key, member)
        if hasattr(self._redis, "expire"):
            await self._redis.expire(idx_key, _USAGE_TTL_SECONDS)

    async def list_usage_summary(
        self,
        date_str: str,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        members = await self._redis.smembers(self._k(f"usage:index:{date_str}"))
        out: list[dict[str, Any]] = []
        for raw_member in sorted(_decode_redis_str(m) for m in members):
            ukey = self._k(f"usage:{date_str}:{raw_member}")
            item: dict[str, Any] | None = None
            if hasattr(self._redis, "hgetall"):
                raw_hash = await self._redis.hgetall(ukey)
                if raw_hash:
                    item = _normalize_usage_hash(raw_hash, date_str=date_str)
            if item is None:
                raw = await self._redis.get(ukey)
                if raw:
                    item = json.loads(raw)
            if item is None:
                continue
            if tenant_id is not None and item.get("tenant_id") != tenant_id:
                continue
            out.append(item)
        return out

    # --- Cross-Pod Interactive Questions ---

    async def register_pending_question(
        self,
        question_id: str,
        payload: dict[str, Any],
        ttl_seconds: int = 180,
    ) -> None:
        key = self._k(f"question:pending:{question_id}")
        await self._redis.set(key, json.dumps(payload, ensure_ascii=False), ex=max(1, int(ttl_seconds)))
        await self._redis.sadd(self._k("question:index"), question_id)

    async def get_pending_question(self, question_id: str) -> dict[str, Any] | None:
        raw = await self._redis.get(self._k(f"question:pending:{question_id}"))
        if not raw:
            return None
        return json.loads(raw)

    async def list_pending_questions(
        self,
        session_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        ids = await self._redis.smembers(self._k("question:index"))
        out: list[dict[str, Any]] = []
        for qid in sorted(_decode_redis_str(i) for i in ids):
            raw = await self._redis.get(self._k(f"question:pending:{qid}"))
            if not raw:
                await self._redis.srem(self._k("question:index"), qid)
                continue
            item = json.loads(raw)
            if session_id is not None and item.get("session_id") != session_id:
                continue
            if tenant_id is not None and item.get("tenant_id", "default") != tenant_id:
                continue
            out.append(item)
        return out

    async def resolve_question(self, question_id: str, answer: dict[str, Any]) -> bool:
        pending_key = self._k(f"question:pending:{question_id}")
        existed = await self._redis.delete(pending_key)
        await self._redis.srem(self._k("question:index"), question_id)
        if not existed:
            return False
        ans_json = json.dumps(answer, ensure_ascii=False)
        await self._redis.set(self._k(f"question:answer:{question_id}"), ans_json, ex=120)
        await self._redis.publish(self._k(f"pubsub:question:{question_id}"), ans_json)
        return True

    async def wait_for_question(
        self,
        question_id: str,
        timeout_seconds: float,
        cancellation_wait: Callable[[], Awaitable[None]] | None = None,
    ) -> dict[str, Any] | None:
        ans_key = self._k(f"question:answer:{question_id}")
        deadline = time.monotonic() + timeout_seconds
        cancel_task = (
            asyncio.create_task(cancellation_wait())
            if cancellation_wait is not None
            else None
        )

        pubsub = self._redis.pubsub() if hasattr(self._redis, "pubsub") else None
        channel = self._k(f"pubsub:question:{question_id}")
        if pubsub is not None:
            await pubsub.subscribe(channel)

        try:
            while True:
                if cancel_task is not None and cancel_task.done():
                    return None
                cached = await self._redis.get(ans_key)
                if cached:
                    await self._redis.delete(ans_key)
                    return json.loads(cached)

                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None

                wait_step = min(self.poll_interval, remaining)
                if pubsub is not None:
                    msg_task = asyncio.create_task(
                        pubsub.get_message(ignore_subscribe_messages=True, timeout=wait_step)
                    )
                    wait_set: set[asyncio.Future[Any]] = {msg_task}
                    if cancel_task is not None:
                        wait_set.add(cancel_task)
                    done, _ = await asyncio.wait(
                        wait_set,
                        timeout=wait_step + 0.02,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if cancel_task is not None and cancel_task in done:
                        msg_task.cancel()
                        return None
                    if msg_task in done:
                        msg = msg_task.result()
                        if msg and msg.get("data"):
                            raw_data = msg["data"]
                            await self._redis.delete(ans_key)
                            if isinstance(raw_data, bytes):
                                raw_data = raw_data.decode("utf-8", errors="replace")
                            return json.loads(raw_data) if isinstance(raw_data, str) else raw_data
                else:
                    if cancel_task is not None:
                        done, _ = await asyncio.wait({cancel_task}, timeout=wait_step)
                        if cancel_task in done:
                            return None
                    else:
                        await asyncio.sleep(wait_step)
        finally:
            if cancel_task is not None:
                cancel_task.cancel()
            if pubsub is not None:
                await pubsub.unsubscribe(channel)
                await pubsub.aclose()

    async def remove_pending_question(self, question_id: str) -> None:
        await self._redis.delete(self._k(f"question:pending:{question_id}"))
        await self._redis.srem(self._k("question:index"), question_id)

    # --- Cross-Pod Steering & Follow-Up Queues ---

    async def enqueue_steering(
        self,
        session_id: str,
        kind: str,
        payload: dict[str, Any],
        ttl_seconds: int = 1800,
        *,
        max_size: int | None = None,
    ) -> None:
        if kind not in _VALID_STEERING_KINDS:
            raise ValueError(f"Unsupported steering kind {kind!r}; expected 'steer' or 'followup'.")
        key = self._k(f"steering:{session_id}:{kind}")
        ttl = max(1, int(ttl_seconds))
        encoded = json.dumps(payload, ensure_ascii=False)
        if hasattr(self._redis, "rpush"):
            await self._redis.rpush(key, encoded)
            if max_size is not None and max_size > 0 and hasattr(self._redis, "ltrim"):
                await self._redis.ltrim(key, -int(max_size), -1)
            if hasattr(self._redis, "expire"):
                await self._redis.expire(key, ttl)
            return
        raw = await self._redis.get(key)
        items = json.loads(raw) if raw else []
        items.append(payload)
        if max_size is not None and max_size > 0 and len(items) > max_size:
            items = items[-int(max_size) :]
        await self._redis.set(key, json.dumps(items, ensure_ascii=False), ex=ttl)

    async def drain_steering(
        self,
        session_id: str,
        kind: str,
        *,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        if kind not in _VALID_STEERING_KINDS:
            raise ValueError(f"Unsupported steering kind {kind!r}; expected 'steer' or 'followup'.")
        key = self._k(f"steering:{session_id}:{kind}")
        if hasattr(self._redis, "rpush") and hasattr(self._redis, "lpop"):
            if hasattr(self._redis, "eval"):
                lim_arg = -1 if limit is None else max(0, int(limit))
                if lim_arg == 0:
                    return []
                raw_items = await self._redis.eval(_LUA_DRAIN_STEERING, 1, key, lim_arg)
                return [json.loads(_decode_redis_str(item)) for item in (raw_items or [])]
            out: list[dict[str, Any]] = []
            while limit is None or len(out) < limit:
                raw_item = await self._redis.lpop(key)
                if raw_item is None:
                    break
                out.append(json.loads(_decode_redis_str(raw_item)))
            return out

        raw = await self._redis.get(key)
        if not raw:
            return []
        items = json.loads(raw)
        if limit is None:
            await self._redis.delete(key)
            return list(items)
        take = max(0, int(limit))
        drained = items[:take]
        rest = items[take:]
        if rest:
            await self._redis.set(key, json.dumps(rest, ensure_ascii=False), ex=1800)
        else:
            await self._redis.delete(key)
        return list(drained)

    async def peek_steering_counts(self, session_id: str) -> dict[str, int]:
        counts: dict[str, int] = {"steer": 0, "followup": 0}
        for kind in ("steer", "followup"):
            key = self._k(f"steering:{session_id}:{kind}")
            if hasattr(self._redis, "llen"):
                counts[kind] = int(await self._redis.llen(key))
            else:
                raw = await self._redis.get(key)
                counts[kind] = len(json.loads(raw)) if raw else 0
        return counts

    async def clear_steering(self, session_id: str) -> None:
        await self._redis.delete(self._k(f"steering:{session_id}:steer"))
        await self._redis.delete(self._k(f"steering:{session_id}:followup"))

    # --- Cross-Pod Admission Slots ---

    async def acquire_admission_slot(
        self,
        session_id: str,
        tenant_id: str = "default",
        *,
        max_global: int = 64,
        max_tenant: int = 16,
        ttl_seconds: int = 300,
    ) -> tuple[bool, str]:
        norm_tenant = tenant_id or "default"
        safe_tenant = _escape_key_part(norm_tenant)
        safe_session = _escape_key_part(session_id)
        now = time.time()
        ttl = max(1, int(ttl_seconds))
        exp = now + ttl
        member = f"{safe_tenant}:{safe_session}:{uuid.uuid4().hex[:10]}"

        if hasattr(self._redis, "eval"):
            g_key = self._k("admission:global")
            t_key = self._k(f"admission:tenant:{safe_tenant}")
            s_key = self._k(f"admission:slot:{safe_tenant}:{safe_session}")
            res = await self._redis.eval(
                _LUA_ACQUIRE_ADMISSION,
                3,
                g_key,
                t_key,
                s_key,
                now,
                exp,
                int(max_global),
                int(max_tenant),
                member,
                ttl + 60,
            )
            status = int(res[0])
            count = int(res[1])
            if status == 1:
                return True, ""
            if status == 0:
                return False, f"Global active turn limit reached ({count}/{max_global})."
            return (
                False,
                f"Tenant '{norm_tenant}' active turn limit reached ({count}/{max_tenant}).",
            )

        # Fallback for FakeAsyncRedis without Lua/ZSET support
        slots_key = self._k("admission:slots")
        raw = await self._redis.get(slots_key)
        slots: dict[str, list[float]] = json.loads(raw) if raw else {}
        for k in list(slots.keys()):
            active = [ts for ts in slots[k] if ts > now]
            if active:
                slots[k] = active
            else:
                slots.pop(k, None)

        total_global = sum(len(v) for v in slots.values())
        if total_global >= max_global:
            await self._redis.set(slots_key, json.dumps(slots), ex=ttl + 60)
            return False, f"Global active turn limit reached ({total_global}/{max_global})."

        tenant_prefix = f"{safe_tenant}:"
        tenant_active = sum(
            len(v) for k, v in slots.items() if k.startswith(tenant_prefix)
        )
        if tenant_active >= max_tenant:
            await self._redis.set(slots_key, json.dumps(slots), ex=ttl + 60)
            return (
                False,
                f"Tenant '{norm_tenant}' active turn limit reached ({tenant_active}/{max_tenant}).",
            )

        slot_map_key = f"{safe_tenant}:{safe_session}"
        slots.setdefault(slot_map_key, []).append(exp)
        await self._redis.set(slots_key, json.dumps(slots), ex=ttl + 60)
        return True, ""

    async def release_admission_slot(
        self,
        session_id: str,
        tenant_id: str = "default",
    ) -> None:
        norm_tenant = tenant_id or "default"
        safe_tenant = _escape_key_part(norm_tenant)
        safe_session = _escape_key_part(session_id)

        if hasattr(self._redis, "eval"):
            g_key = self._k("admission:global")
            t_key = self._k(f"admission:tenant:{safe_tenant}")
            s_key = self._k(f"admission:slot:{safe_tenant}:{safe_session}")
            await self._redis.eval(_LUA_RELEASE_ADMISSION, 3, g_key, t_key, s_key)
            return

        slots_key = self._k("admission:slots")
        raw = await self._redis.get(slots_key)
        if not raw:
            return
        slots: dict[str, list[float]] = json.loads(raw)
        slot_map_key = f"{safe_tenant}:{safe_session}"
        active = slots.get(slot_map_key)
        if active:
            active.pop(0)
            if not active:
                slots.pop(slot_map_key, None)
        await self._redis.set(slots_key, json.dumps(slots), ex=360)

    # --- Cross-Pod JWT Revocation ---

    async def revoke_jti(self, jti: str, ttl_seconds: int = 86400 * 7) -> None:
        if not jti:
            return
        await self._redis.set(
            self._k(f"auth:revoked:{jti}"),
            "1",
            ex=max(1, int(ttl_seconds)),
        )

    async def is_jti_revoked(self, jti: str) -> bool:
        if not jti:
            return False
        val = await self._redis.get(self._k(f"auth:revoked:{jti}"))
        return bool(val)

    # --- Cross-Pod Control-Plane Event Broadcast ---

    async def publish_control_plane_event(
        self,
        topic: str,
        payload: dict[str, Any],
    ) -> int:
        envelope = json.dumps(
            {
                "topic": topic,
                "payload": dict(payload),
                "timestamp_ms": int(time.time() * 1000),
            },
            ensure_ascii=False,
        )
        delivered = int(await self._redis.publish(self._k("pubsub:control_plane"), envelope))
        if topic and topic != "*":
            delivered += int(
                await self._redis.publish(self._k(f"pubsub:control_plane:{topic}"), envelope)
            )
        return delivered

    async def subscribe_control_plane_events(
        self,
        topic: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        channel = (
            self._k(f"pubsub:control_plane:{topic}")
            if topic and topic != "*"
            else self._k("pubsub:control_plane")
        )
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(channel)
        try:
            while True:
                msg = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=self.poll_interval
                )
                if msg and msg.get("data"):
                    raw_data = _decode_redis_str(msg["data"])
                    yield json.loads(raw_data)
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()

    async def aclose(self) -> None:
        if self._owns_client and hasattr(self._redis, "aclose"):
            await self._redis.aclose()


def create_coordination_backend(redis_url: str | None = None) -> CoordinationBackend:
    url = (redis_url or "").strip()
    if url:
        return RedisCoordinationBackend(redis_url=url)
    return InMemoryCoordinationBackend()
