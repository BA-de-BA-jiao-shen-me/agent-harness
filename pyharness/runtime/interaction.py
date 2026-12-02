from __future__ import annotations

import asyncio
import inspect
import json
import logging
import time
import uuid
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Awaitable, Callable, Iterator, Literal

from pydantic import BaseModel, Field

from pyharness.runtime.governance import CancellationToken, TurnCancelledError
from pyharness.runtime.schemas import RiskLevel, ToolSpec
from pyharness.security.auth import current_principal

if TYPE_CHECKING:
    from pyharness.infra.coordination import CoordinationBackend
    from pyharness.security.auth import Principal

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 1. Active Turn Execution Context
# ---------------------------------------------------------------------------


@dataclass
class ActiveTurnContext:
    """Turn-scoped execution metadata propagated to tools via ContextVar."""

    session_id: str
    turn_id: str
    cancellation: CancellationToken | None = None
    owner_user_id: str = "anonymous"
    tenant_id: str = "default"


current_turn_context: ContextVar[ActiveTurnContext | None] = ContextVar(
    "pyharness_turn_context", default=None
)


@contextmanager
def use_turn_context(ctx: ActiveTurnContext | None) -> Iterator[None]:
    """Bind an ActiveTurnContext for the duration of a turn execution block."""
    token = current_turn_context.set(ctx)
    try:
        yield
    finally:
        current_turn_context.reset(token)


# ---------------------------------------------------------------------------
# 2. Dual-Queue Turn Steering & Follow-up Inbox
# ---------------------------------------------------------------------------


class SteeringMessage(BaseModel):
    """Mid-turn steering directive or queued post-turn follow-up message."""

    message_id: str = Field(default_factory=lambda: f"msg_{uuid.uuid4().hex[:10]}")
    session_id: str
    content: str
    kind: Literal["steer", "followup"] = "steer"
    user_id: str = "anonymous"
    tenant_id: str = "default"
    created_at_ms: int = Field(default_factory=lambda: int(time.time() * 1000))


class TurnSteeringQueue:
    """
    Per-session dual queue separating mid-turn steering interrupts from
    post-turn follow-up prompts, with bounded queue depth, idle-bucket eviction,
    and optional cross-Pod `CoordinationBackend` delegation.
    """

    def __init__(
        self,
        coordination: CoordinationBackend | None = None,
        max_queue_size: int = 20,
    ) -> None:
        self._coordination = coordination
        self.max_queue_size = max(1, int(max_queue_size))
        self._steers: dict[str, deque[SteeringMessage]] = {}
        self._followups: dict[str, deque[SteeringMessage]] = {}
        self._last_activity: dict[str, float] = {}

    def _local_bucket(
        self,
        store: dict[str, deque[SteeringMessage]],
        session_id: str,
    ) -> deque[SteeringMessage]:
        bucket = store.get(session_id)
        if bucket is None:
            bucket = deque(maxlen=self.max_queue_size)
            store[session_id] = bucket
        return bucket

    @staticmethod
    def _shared_coord_buckets(
        coord: Any,
    ) -> dict[tuple[str, str], deque[dict[str, Any]]]:
        buckets = getattr(coord, "_pyharness_steering_buckets", None)
        if buckets is None:
            buckets = {}
            setattr(coord, "_pyharness_steering_buckets", buckets)
        return buckets

    async def _coord_enqueue(
        self,
        session_id: str,
        kind: Literal["steer", "followup"],
        msg: SteeringMessage,
    ) -> bool:
        coord = self._coordination
        if coord is None:
            return False
        payload = msg.model_dump()

        # 1. Native CoordinationBackend method (if exposed)
        if kind == "steer" and callable(getattr(coord, "enqueue_steer", None)):
            await coord.enqueue_steer(session_id, payload, max_size=self.max_queue_size)
            return True
        if kind == "followup" and callable(getattr(coord, "enqueue_followup", None)):
            await coord.enqueue_followup(session_id, payload, max_size=self.max_queue_size)
            return True
        if callable(getattr(coord, "enqueue_steering", None)):
            await coord.enqueue_steering(
                session_id, kind, payload, max_size=self.max_queue_size
            )
            return True

        # 2. RedisCoordinationBackend wire-level list/key fallback
        redis = getattr(coord, "_redis", None)
        if redis is not None:
            key = (
                coord._k(f"steering:{session_id}:{kind}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:steering:{session_id}:{kind}"
            )
            encoded = json.dumps(payload, ensure_ascii=False)
            if hasattr(redis, "rpush") and hasattr(redis, "ltrim"):
                await redis.rpush(key, encoded)
                await redis.ltrim(key, -self.max_queue_size, -1)
                if hasattr(redis, "expire"):
                    await redis.expire(key, 86400)
            else:
                raw = await redis.get(key)
                items = json.loads(raw) if raw else []
                if not isinstance(items, list):
                    items = []
                items.append(payload)
                if len(items) > self.max_queue_size:
                    items = items[-self.max_queue_size :]
                await redis.set(key, json.dumps(items, ensure_ascii=False), ex=86400)
            return True

        # 3. Shared InMemoryCoordinationBackend fallback
        buckets = self._shared_coord_buckets(coord)
        bkey = (session_id, kind)
        q = buckets.get(bkey)
        if q is None:
            q = deque(maxlen=self.max_queue_size)
            buckets[bkey] = q
        q.append(payload)
        return True

    async def _coord_drain(
        self,
        session_id: str,
        kind: Literal["steer", "followup"],
    ) -> list[SteeringMessage]:
        coord = self._coordination
        if coord is None:
            return []

        raw_items: list[Any] = []
        if kind == "steer" and callable(getattr(coord, "drain_steers", None)):
            raw_items = list(await coord.drain_steers(session_id) or [])
        elif kind == "followup" and callable(getattr(coord, "drain_followups", None)):
            raw_items = list(await coord.drain_followups(session_id) or [])
        elif callable(getattr(coord, "drain_steering", None)):
            raw_items = list(await coord.drain_steering(session_id, kind) or [])
        elif getattr(coord, "_redis", None) is not None:
            redis = coord._redis
            key = (
                coord._k(f"steering:{session_id}:{kind}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:steering:{session_id}:{kind}"
            )
            if hasattr(redis, "lrange"):
                entries = await redis.lrange(key, 0, -1)
                if entries:
                    await redis.delete(key)
                    for item in entries:
                        if isinstance(item, bytes):
                            item = item.decode("utf-8", errors="replace")
                        raw_items.append(json.loads(item) if isinstance(item, str) else item)
            else:
                raw = await redis.get(key)
                if raw:
                    await redis.delete(key)
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        raw_items = parsed
        else:
            buckets = self._shared_coord_buckets(coord)
            q = buckets.pop((session_id, kind), None)
            if q:
                raw_items = list(q)

        out: list[SteeringMessage] = []
        for item in raw_items:
            if isinstance(item, SteeringMessage):
                out.append(item)
            elif isinstance(item, dict):
                try:
                    out.append(SteeringMessage.model_validate(item))
                except Exception:
                    continue
        return out

    async def _coord_peek_len(
        self,
        session_id: str,
        kind: Literal["steer", "followup"],
    ) -> int:
        coord = self._coordination
        if coord is None:
            return 0
        if callable(getattr(coord, "peek_steering_counts", None)):
            counts = await coord.peek_steering_counts(session_id)
            if isinstance(counts, dict):
                return int(counts.get(kind, 0))
        if getattr(coord, "_redis", None) is not None:
            redis = coord._redis
            key = (
                coord._k(f"steering:{session_id}:{kind}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:steering:{session_id}:{kind}"
            )
            if hasattr(redis, "llen"):
                return int(await redis.llen(key))
            raw = await redis.get(key)
            if not raw:
                return 0
            parsed = json.loads(raw)
            return len(parsed) if isinstance(parsed, list) else 0
        buckets = self._shared_coord_buckets(coord)
        return len(buckets.get((session_id, kind), ()))

    def enqueue_steer(
        self,
        session_id: str,
        content: str,
        *,
        user_id: str = "anonymous",
        tenant_id: str = "default",
    ) -> SteeringMessage:
        msg = SteeringMessage(
            session_id=session_id,
            content=content,
            kind="steer",
            user_id=user_id,
            tenant_id=tenant_id,
        )
        self._local_bucket(self._steers, session_id).append(msg)
        self._last_activity[session_id] = time.time()
        return msg

    def enqueue_followup(
        self,
        session_id: str,
        content: str,
        *,
        user_id: str = "anonymous",
        tenant_id: str = "default",
    ) -> SteeringMessage:
        msg = SteeringMessage(
            session_id=session_id,
            content=content,
            kind="followup",
            user_id=user_id,
            tenant_id=tenant_id,
        )
        self._local_bucket(self._followups, session_id).append(msg)
        self._last_activity[session_id] = time.time()
        return msg

    async def aenqueue_steer(
        self,
        session_id: str,
        content: str,
        *,
        user_id: str = "anonymous",
        tenant_id: str = "default",
    ) -> SteeringMessage:
        msg = SteeringMessage(
            session_id=session_id,
            content=content,
            kind="steer",
            user_id=user_id,
            tenant_id=tenant_id,
        )
        self._last_activity[session_id] = time.time()
        if self._coordination is not None:
            await self._coord_enqueue(session_id, "steer", msg)
            return msg
        self._local_bucket(self._steers, session_id).append(msg)
        return msg

    async def aenqueue_followup(
        self,
        session_id: str,
        content: str,
        *,
        user_id: str = "anonymous",
        tenant_id: str = "default",
    ) -> SteeringMessage:
        msg = SteeringMessage(
            session_id=session_id,
            content=content,
            kind="followup",
            user_id=user_id,
            tenant_id=tenant_id,
        )
        self._last_activity[session_id] = time.time()
        if self._coordination is not None:
            await self._coord_enqueue(session_id, "followup", msg)
            return msg
        self._local_bucket(self._followups, session_id).append(msg)
        return msg

    def has_steer(self, session_id: str) -> bool:
        return bool(self._steers.get(session_id))

    async def ahas_steer(self, session_id: str) -> bool:
        if self.has_steer(session_id):
            return True
        if self._coordination is not None:
            return (await self._coord_peek_len(session_id, "steer")) > 0
        return False

    def pop_steer(self, session_id: str) -> SteeringMessage | None:
        bucket = self._steers.get(session_id)
        if not bucket:
            return None
        msg = bucket.popleft()
        self._last_activity[session_id] = time.time()
        return msg

    def pop_all_steers(self, session_id: str) -> list[SteeringMessage]:
        bucket = self._steers.get(session_id)
        if not bucket:
            return []
        items = list(bucket)
        bucket.clear()
        self._last_activity[session_id] = time.time()
        return items

    async def adrain_steers(self, session_id: str) -> list[SteeringMessage]:
        local_items = self.pop_all_steers(session_id)
        dist_items = await self._coord_drain(session_id, "steer")
        if not dist_items:
            return local_items
        seen: set[str] = set()
        merged: list[SteeringMessage] = []
        for item in (*local_items, *dist_items):
            if item.message_id not in seen:
                seen.add(item.message_id)
                merged.append(item)
        self._last_activity[session_id] = time.time()
        return merged

    def has_followup(self, session_id: str) -> bool:
        return bool(self._followups.get(session_id))

    async def ahas_followup(self, session_id: str) -> bool:
        if self.has_followup(session_id):
            return True
        if self._coordination is not None:
            return (await self._coord_peek_len(session_id, "followup")) > 0
        return False

    def pop_followup(self, session_id: str) -> SteeringMessage | None:
        bucket = self._followups.get(session_id)
        if not bucket:
            return None
        msg = bucket.popleft()
        self._last_activity[session_id] = time.time()
        return msg

    async def adrain_followups(self, session_id: str) -> list[SteeringMessage]:
        bucket = self._followups.get(session_id)
        local_items = list(bucket) if bucket else []
        if bucket:
            bucket.clear()
        dist_items = await self._coord_drain(session_id, "followup")
        if not dist_items:
            return local_items
        seen: set[str] = set()
        merged: list[SteeringMessage] = []
        for item in (*local_items, *dist_items):
            if item.message_id not in seen:
                seen.add(item.message_id)
                merged.append(item)
        self._last_activity[session_id] = time.time()
        return merged

    async def apop_followup(self, session_id: str) -> SteeringMessage | None:
        local = self.pop_followup(session_id)
        if local is not None:
            return local
        if self._coordination is None:
            return None
        coord = self._coordination
        if callable(getattr(coord, "pop_followup", None)):
            raw = await coord.pop_followup(session_id)
            if isinstance(raw, SteeringMessage):
                return raw
            if isinstance(raw, dict):
                return SteeringMessage.model_validate(raw)
            return None
        dist_items = await self._coord_drain(session_id, "followup")
        if not dist_items:
            return None
        if len(dist_items) > 1:
            local_q = self._local_bucket(self._followups, session_id)
            for extra in dist_items[1:]:
                local_q.append(extra)
        self._last_activity[session_id] = time.time()
        return dist_items[0]

    def peek_counts(self, session_id: str) -> dict[str, int]:
        return {
            "steer": len(self._steers.get(session_id, ())),
            "followup": len(self._followups.get(session_id, ())),
        }

    async def apeek_counts(self, session_id: str) -> dict[str, int]:
        steer_cnt = len(self._steers.get(session_id, ()))
        followup_cnt = len(self._followups.get(session_id, ()))
        if self._coordination is not None:
            steer_cnt += await self._coord_peek_len(session_id, "steer")
            followup_cnt += await self._coord_peek_len(session_id, "followup")
        return {"steer": steer_cnt, "followup": followup_cnt}

    def clear_session(self, session_id: str) -> None:
        self._steers.pop(session_id, None)
        self._followups.pop(session_id, None)
        self._last_activity.pop(session_id, None)

    async def aclear_session(self, session_id: str) -> None:
        self.clear_session(session_id)
        if self._coordination is not None:
            await self._coord_drain(session_id, "steer")
            await self._coord_drain(session_id, "followup")

    def evict_idle(
        self,
        max_idle_seconds: float,
        active_sessions: set[str] | None = None,
    ) -> int:
        """Evict empty or stale non-active session buckets older than `max_idle_seconds`."""
        now = time.time()
        active = active_sessions or set()
        all_sessions = (
            set(self._last_activity.keys())
            | set(self._steers.keys())
            | set(self._followups.keys())
        )
        evicted = 0
        for sid in all_sessions:
            if sid in active:
                continue
            last_ts = self._last_activity.get(sid, 0.0)
            if (now - last_ts) >= max_idle_seconds:
                self.clear_session(sid)
                evicted += 1
        return evicted


# ---------------------------------------------------------------------------
# 3. Interactive Clarification Broker (Human-in-the-Loop User Questions)
# ---------------------------------------------------------------------------


class QuestionAuthorizationError(PermissionError):
    """Raised when a caller is not authorized to answer a pending user question."""


class QuestionOption(BaseModel):
    """Selectable option presented in an interactive clarification prompt."""

    id: str
    label: str
    description: str = ""


class UserQuestionAnswer(BaseModel):
    """Structured answer returned by a user (or timeout guard) for a clarification request."""

    question_id: str
    selected_options: list[str] = Field(default_factory=list)
    free_text: str = ""
    answered_by: str = "anonymous"
    timed_out: bool = False


@dataclass
class PendingUserQuestion:
    """In-flight clarification request awaiting user input or cancellation/timeout."""

    question_id: str
    session_id: str
    turn_id: str
    question: str
    options: list[QuestionOption]
    allow_free_text: bool
    multi_select: bool
    owner_user_id: str
    tenant_id: str
    created_at_ms: int
    future: asyncio.Future[UserQuestionAnswer] = field(repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "question": self.question,
            "options": [opt.model_dump() for opt in self.options],
            "allow_free_text": self.allow_free_text,
            "multi_select": self.multi_select,
            "owner_user_id": self.owner_user_id,
            "tenant_id": self.tenant_id,
            "created_at_ms": self.created_at_ms,
        }


def _normalize_options(
    options: list[str | dict[str, Any] | QuestionOption] | None,
) -> list[QuestionOption]:
    if not options:
        return []
    normalized: list[QuestionOption] = []
    for idx, item in enumerate(options, start=1):
        if isinstance(item, QuestionOption):
            normalized.append(item)
        elif isinstance(item, str):
            text = item.strip()
            if not text:
                continue
            normalized.append(QuestionOption(id=f"opt_{idx}", label=text))
        elif isinstance(item, dict):
            opt_id = str(item.get("id") or f"opt_{idx}")
            label = str(item.get("label") or item.get("text") or item.get("title") or opt_id)
            description = str(item.get("description") or "")
            normalized.append(
                QuestionOption(id=opt_id, label=label, description=description)
            )
        else:
            normalized.append(QuestionOption(id=f"opt_{idx}", label=str(item)))
    return normalized


class UserQuestionBroker:
    """
    Async interactive clarification broker allowing tools (`ask_user_question`) to
    pause a turn, solicit structured/free-text input from the authorized session owner,
    and resume cleanly on answer, cancellation, or timeout — both locally and across Pods
    when wired with a `CoordinationBackend`.
    """

    def __init__(
        self,
        default_timeout_seconds: float = 120.0,
        coordination: CoordinationBackend | None = None,
    ) -> None:
        self.default_timeout_seconds = float(default_timeout_seconds)
        self._coordination = coordination
        self._pending: dict[str, PendingUserQuestion] = {}
        self._registered_in_coord: set[str] = set()

    @staticmethod
    def _shared_coord_questions(coord: Any) -> dict[str, Any]:
        state = getattr(coord, "_pyharness_question_state", None)
        if state is None:
            state = {"pending": {}, "waiters": {}, "answers": {}}
            setattr(coord, "_pyharness_question_state", state)
        return state

    async def _coord_register_question(
        self,
        question_id: str,
        payload: dict[str, Any],
        ttl_seconds: int,
    ) -> None:
        coord = self._coordination
        if coord is None:
            return
        if callable(getattr(coord, "register_pending_question", None)):
            await coord.register_pending_question(
                question_id, payload, ttl_seconds=ttl_seconds
            )
            return
        redis = getattr(coord, "_redis", None)
        if redis is not None:
            key = (
                coord._k(f"question:pending:{question_id}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:question:pending:{question_id}"
            )
            idx_key = (
                coord._k("question:index")
                if callable(getattr(coord, "_k", None))
                else "pyharness:question:index"
            )
            await redis.set(key, json.dumps(payload, ensure_ascii=False), ex=ttl_seconds)
            await redis.sadd(idx_key, question_id)
            return
        state = self._shared_coord_questions(coord)
        state["pending"][question_id] = (time.monotonic() + ttl_seconds, dict(payload))

    async def _coord_get_question(self, question_id: str) -> dict[str, Any] | None:
        coord = self._coordination
        if coord is None:
            return None
        if callable(getattr(coord, "get_pending_question", None)):
            return await coord.get_pending_question(question_id)
        redis = getattr(coord, "_redis", None)
        if redis is not None:
            key = (
                coord._k(f"question:pending:{question_id}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:question:pending:{question_id}"
            )
            raw = await redis.get(key)
            return json.loads(raw) if raw else None
        state = self._shared_coord_questions(coord)
        entry = state["pending"].get(question_id)
        if entry is None:
            return None
        exp, data = entry
        if exp <= time.monotonic():
            state["pending"].pop(question_id, None)
            return None
        return dict(data)

    async def _coord_list_questions(
        self,
        session_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        coord = self._coordination
        if coord is None:
            return []
        if callable(getattr(coord, "list_pending_questions", None)):
            return list(
                await coord.list_pending_questions(
                    session_id=session_id, tenant_id=tenant_id
                )
            )
        redis = getattr(coord, "_redis", None)
        if redis is not None:
            idx_key = (
                coord._k("question:index")
                if callable(getattr(coord, "_k", None))
                else "pyharness:question:index"
            )
            ids = await redis.smembers(idx_key)
            out: list[dict[str, Any]] = []
            for qid in sorted(ids):
                key = (
                    coord._k(f"question:pending:{qid}")
                    if callable(getattr(coord, "_k", None))
                    else f"pyharness:question:pending:{qid}"
                )
                raw = await redis.get(key)
                if not raw:
                    await redis.srem(idx_key, qid)
                    continue
                item = json.loads(raw)
                if session_id is not None and item.get("session_id") != session_id:
                    continue
                if tenant_id is not None and item.get("tenant_id", "default") != tenant_id:
                    continue
                out.append(item)
            return out
        state = self._shared_coord_questions(coord)
        now = time.monotonic()
        out = []
        for qid, (exp, data) in list(state["pending"].items()):
            if exp <= now:
                state["pending"].pop(qid, None)
                continue
            if session_id is not None and data.get("session_id") != session_id:
                continue
            if tenant_id is not None and data.get("tenant_id", "default") != tenant_id:
                continue
            out.append(dict(data))
        return out

    async def _coord_resolve_question(
        self,
        question_id: str,
        answer_payload: dict[str, Any],
    ) -> bool:
        coord = self._coordination
        if coord is None:
            return False
        for meth_name in ("resolve_question", "answer_question", "submit_question_answer"):
            fn = getattr(coord, meth_name, None)
            if callable(fn):
                return bool(await fn(question_id, answer_payload))
        redis = getattr(coord, "_redis", None)
        if redis is not None:
            pending_key = (
                coord._k(f"question:pending:{question_id}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:question:pending:{question_id}"
            )
            idx_key = (
                coord._k("question:index")
                if callable(getattr(coord, "_k", None))
                else "pyharness:question:index"
            )
            ans_key = (
                coord._k(f"question:answer:{question_id}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:question:answer:{question_id}"
            )
            channel = (
                coord._k(f"pubsub:question:{question_id}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:pubsub:question:{question_id}"
            )
            existed = await redis.delete(pending_key)
            await redis.srem(idx_key, question_id)
            if not existed:
                return False
            ans_json = json.dumps(answer_payload, ensure_ascii=False)
            await redis.set(ans_key, ans_json, ex=120)
            await redis.publish(channel, ans_json)
            return True
        state = self._shared_coord_questions(coord)
        existed = question_id in state["pending"]
        state["pending"].pop(question_id, None)
        if not existed and question_id not in state["waiters"]:
            return False
        state["answers"][question_id] = (time.monotonic() + 60.0, dict(answer_payload))
        for fut in state["waiters"].pop(question_id, []):
            if not fut.done():
                fut.set_result(dict(answer_payload))
        return True

    async def _coord_wait_question(
        self,
        question_id: str,
        timeout_seconds: float,
        cancellation_wait: Callable[[], Awaitable[None]],
    ) -> dict[str, Any] | None:
        coord = self._coordination
        if coord is None:
            return None
        if callable(getattr(coord, "wait_for_question", None)):
            return await coord.wait_for_question(
                question_id=question_id,
                timeout_seconds=timeout_seconds,
                cancellation_wait=cancellation_wait,
            )
        redis = getattr(coord, "_redis", None)
        if redis is not None:
            ans_key = (
                coord._k(f"question:answer:{question_id}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:question:answer:{question_id}"
            )
            channel = (
                coord._k(f"pubsub:question:{question_id}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:pubsub:question:{question_id}"
            )
            poll_interval = float(getattr(coord, "poll_interval", 0.05))
            deadline = time.monotonic() + timeout_seconds
            cancel_task = asyncio.create_task(cancellation_wait())
            pubsub = redis.pubsub() if hasattr(redis, "pubsub") else None
            if pubsub is not None:
                await pubsub.subscribe(channel)
            try:
                while True:
                    if cancel_task.done():
                        return None
                    cached = await redis.get(ans_key)
                    if cached:
                        await redis.delete(ans_key)
                        return json.loads(cached)
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return None
                    wait_step = min(poll_interval, remaining)
                    if pubsub is not None:
                        msg_task = asyncio.create_task(
                            pubsub.get_message(
                                ignore_subscribe_messages=True, timeout=wait_step
                            )
                        )
                        done, _ = await asyncio.wait(
                            {msg_task, cancel_task},
                            timeout=wait_step + 0.02,
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        if cancel_task in done:
                            msg_task.cancel()
                            await asyncio.gather(msg_task, return_exceptions=True)
                            return None
                        if msg_task in done:
                            msg = msg_task.result()
                            if msg and msg.get("data"):
                                raw_data = msg["data"]
                                await redis.delete(ans_key)
                                return (
                                    json.loads(raw_data)
                                    if isinstance(raw_data, str)
                                    else raw_data
                                )
                        else:
                            msg_task.cancel()
                            await asyncio.gather(msg_task, return_exceptions=True)
                    else:
                        done, _ = await asyncio.wait({cancel_task}, timeout=wait_step)
                        if cancel_task in done:
                            return None
            finally:
                cancel_task.cancel()
                await asyncio.gather(cancel_task, return_exceptions=True)
                if pubsub is not None:
                    await pubsub.unsubscribe(channel)
                    await pubsub.aclose()

        state = self._shared_coord_questions(coord)
        if question_id in state["answers"]:
            _, ans = state["answers"].pop(question_id)
            return ans
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        state["waiters"].setdefault(question_id, []).append(fut)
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
            await asyncio.gather(cancel_task, return_exceptions=True)
            waiters = state["waiters"].get(question_id, [])
            if fut in waiters:
                waiters.remove(fut)

    async def _coord_remove_question(self, question_id: str) -> None:
        coord = self._coordination
        if coord is None:
            return
        if callable(getattr(coord, "remove_pending_question", None)):
            await coord.remove_pending_question(question_id)
            return
        redis = getattr(coord, "_redis", None)
        if redis is not None:
            pending_key = (
                coord._k(f"question:pending:{question_id}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:question:pending:{question_id}"
            )
            idx_key = (
                coord._k("question:index")
                if callable(getattr(coord, "_k", None))
                else "pyharness:question:index"
            )
            await redis.delete(pending_key)
            await redis.srem(idx_key, question_id)
            return
        state = self._shared_coord_questions(coord)
        state["pending"].pop(question_id, None)
        state["waiters"].pop(question_id, None)

    def create_question(
        self,
        *,
        session_id: str,
        turn_id: str,
        question: str,
        options: list[str | dict[str, Any] | QuestionOption] | None = None,
        allow_free_text: bool = True,
        multi_select: bool = False,
        owner_user_id: str = "anonymous",
        tenant_id: str = "default",
    ) -> PendingUserQuestion:
        loop = asyncio.get_running_loop()
        question_id = f"q_{uuid.uuid4().hex[:10]}"
        req = PendingUserQuestion(
            question_id=question_id,
            session_id=session_id,
            turn_id=turn_id,
            question=question,
            options=_normalize_options(options),
            allow_free_text=bool(allow_free_text),
            multi_select=bool(multi_select),
            owner_user_id=owner_user_id,
            tenant_id=tenant_id,
            created_at_ms=int(time.time() * 1000),
            future=loop.create_future(),
        )
        self._pending[question_id] = req
        return req

    async def register_pending(
        self,
        req: PendingUserQuestion,
        timeout_seconds: float | None = None,
    ) -> None:
        """Register `req` in distributed coordination BEFORE emitting QUESTION_REQUIRED."""
        if (
            self._coordination is not None
            and req.question_id not in self._registered_in_coord
        ):
            eff_timeout = (
                self.default_timeout_seconds
                if timeout_seconds is None
                else float(timeout_seconds)
            )
            await self._coord_register_question(
                req.question_id,
                req.to_dict(),
                ttl_seconds=max(30, int(eff_timeout) + 30),
            )
            self._registered_in_coord.add(req.question_id)

    async def cancel_pending(self, question_id: str) -> None:
        """Idempotently clean up a pending question locally and in distributed coordination."""
        req = self._pending.pop(question_id, None)
        was_registered = question_id in self._registered_in_coord
        self._registered_in_coord.discard(question_id)
        if req is not None and not req.future.done():
            req.future.cancel()
        if self._coordination is not None and (was_registered or req is not None):
            try:
                await self._coord_remove_question(question_id)
            except Exception as exc:
                logger.warning(
                    "Failed to remove pending question '%s' from coordination: %s",
                    question_id,
                    exc,
                )

    async def wait_for_answer(
        self,
        req: PendingUserQuestion,
        *,
        cancellation: CancellationToken | None = None,
        timeout_seconds: float | None = None,
    ) -> UserQuestionAnswer:
        eff_timeout = (
            self.default_timeout_seconds
            if timeout_seconds is None
            else float(timeout_seconds)
        )
        cancel_task: asyncio.Task[None] | None = None
        dist_task: asyncio.Task[dict[str, Any] | None] | None = None
        try:
            await self.register_pending(req, timeout_seconds=eff_timeout)

            if cancellation is not None and cancellation.is_cancelled:
                raise TurnCancelledError(cancellation.reason or "cancelled_during_question")
            if req.future.done():
                return req.future.result()

            wait_set: set[asyncio.Future[Any]] = {req.future}
            if cancellation is not None:
                cancel_task = asyncio.create_task(cancellation.wait())
                wait_set.add(cancel_task)

            if self._coordination is not None:
                async def _never_cancel() -> None:
                    await asyncio.Event().wait()

                cancel_wait_fn = (
                    cancellation.wait if cancellation is not None else _never_cancel
                )
                dist_task = asyncio.create_task(
                    self._coord_wait_question(
                        question_id=req.question_id,
                        timeout_seconds=eff_timeout,
                        cancellation_wait=cancel_wait_fn,
                    )
                )
                wait_set.add(dist_task)

            done, _ = await asyncio.wait(
                wait_set,
                timeout=eff_timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if cancel_task is not None and (
                cancel_task in done
                or (cancellation is not None and cancellation.is_cancelled)
            ):
                reason = cancellation.reason if cancellation is not None else ""
                raise TurnCancelledError(reason or "cancelled_during_question")
            if req.future in done:
                return req.future.result()
            if dist_task is not None and dist_task in done:
                dist_res = dist_task.result()
                if dist_res is not None:
                    return UserQuestionAnswer(
                        question_id=req.question_id,
                        selected_options=[
                            str(opt) for opt in (dist_res.get("selected_options") or [])
                        ],
                        free_text=str(dist_res.get("free_text") or ""),
                        answered_by=str(dist_res.get("answered_by") or "anonymous"),
                        timed_out=bool(dist_res.get("timed_out", False)),
                    )

            return UserQuestionAnswer(
                question_id=req.question_id,
                free_text="[Timed Out] No user answer received.",
                timed_out=True,
            )
        finally:
            to_await: list[asyncio.Task[Any]] = []
            if cancel_task is not None:
                cancel_task.cancel()
                to_await.append(cancel_task)
            if dist_task is not None:
                dist_task.cancel()
                to_await.append(dist_task)
            if to_await:
                await asyncio.gather(*to_await, return_exceptions=True)
            if not req.future.done():
                req.future.cancel()
            self._pending.pop(req.question_id, None)
            self._registered_in_coord.discard(req.question_id)
            if self._coordination is not None:
                await self._coord_remove_question(req.question_id)

    @staticmethod
    def _validate_answer_authority(
        question_id: str,
        pending_meta: dict[str, Any],
        principal: Principal | None,
    ) -> None:
        if principal is not None and not principal.is_admin:
            pending_tenant = str(pending_meta.get("tenant_id") or "default")
            pending_owner = str(pending_meta.get("owner_user_id") or "anonymous")
            if pending_tenant != principal.tenant_id:
                raise QuestionAuthorizationError("Cross-tenant question answer denied.")
            if pending_owner != "anonymous" and principal.user_id != pending_owner:
                raise QuestionAuthorizationError(
                    f"Only session owner '{pending_owner}' or admin may answer question '{question_id}'."
                )

    def submit_answer(
        self,
        question_id: str,
        *,
        selected_options: list[str] | None = None,
        free_text: str = "",
        principal: Principal | None = None,
    ) -> bool:
        req = self._pending.get(question_id)
        if req is None or req.future.done():
            return False

        self._validate_answer_authority(question_id, req.to_dict(), principal)

        answered_by = principal.user_id if principal is not None else "anonymous"
        answer = UserQuestionAnswer(
            question_id=question_id,
            selected_options=[str(opt) for opt in (selected_options or [])],
            free_text=str(free_text or ""),
            answered_by=answered_by,
            timed_out=False,
        )
        req.future.set_result(answer)

        if self._coordination is not None:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(
                    self._coord_resolve_question(question_id, answer.model_dump())
                )
            except RuntimeError:
                pass
        return True

    async def asubmit_answer(
        self,
        question_id: str,
        *,
        selected_options: list[str] | None = None,
        free_text: str = "",
        principal: Principal | None = None,
    ) -> bool:
        """Async cross-Pod answer submission verifying tenant/owner authority before resolving."""
        req = self._pending.get(question_id)
        pending_meta: dict[str, Any] | None = (
            req.to_dict() if (req is not None and not req.future.done()) else None
        )
        if pending_meta is None and self._coordination is not None:
            pending_meta = await self._coord_get_question(question_id)

        if pending_meta is None:
            return False

        self._validate_answer_authority(question_id, pending_meta, principal)

        answered_by = principal.user_id if principal is not None else "anonymous"
        answer = UserQuestionAnswer(
            question_id=question_id,
            selected_options=[str(opt) for opt in (selected_options or [])],
            free_text=str(free_text or ""),
            answered_by=answered_by,
            timed_out=False,
        )
        local_ok = False
        if req is not None and not req.future.done():
            req.future.set_result(answer)
            local_ok = True

        dist_ok = False
        if self._coordination is not None:
            dist_ok = await self._coord_resolve_question(
                question_id, answer.model_dump()
            )
        return local_ok or dist_ok

    def list_pending(
        self,
        *,
        session_id: str | None = None,
        tenant_id: str | None = None,
        is_admin: bool = False,
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for req in self._pending.values():
            if req.future.done():
                continue
            if session_id is not None and req.session_id != session_id:
                continue
            if not is_admin and tenant_id is not None and req.tenant_id != tenant_id:
                continue
            items.append(req.to_dict())
        return items

    async def list_pending_async(
        self,
        *,
        session_id: str | None = None,
        tenant_id: str | None = None,
        is_admin: bool = False,
    ) -> list[dict[str, Any]]:
        """Return local + cross-Pod pending clarification questions filtered by tenant/session."""
        merged: dict[str, dict[str, Any]] = {
            item["question_id"]: item
            for item in self.list_pending(
                session_id=session_id,
                tenant_id=tenant_id,
                is_admin=is_admin,
            )
        }
        if self._coordination is not None:
            dist_items = await self._coord_list_questions(
                session_id=session_id,
                tenant_id=None if is_admin else tenant_id,
            )
            for item in dist_items:
                qid = str(item.get("question_id") or "")
                if qid:
                    merged.setdefault(qid, item)
        return list(merged.values())

    def register_tools(
        self,
        registry: Any,
        *,
        on_question_required: Callable[[str, str, dict[str, Any]], Awaitable[None]] | None = None,
        on_question_answered: Callable[[str, str, dict[str, Any]], Awaitable[None]] | None = None,
    ) -> None:
        """Mount the `ask_user_question` interactive clarification tool into `registry`."""

        async def _ask_user_question_handler(
            question: str,
            options: list[Any] | None = None,
            allow_free_text: bool = True,
            multi_select: bool = False,
        ) -> str:
            turn_ctx = current_turn_context.get()
            principal = current_principal.get()

            session_id = turn_ctx.session_id if turn_ctx is not None else "default"
            turn_id = turn_ctx.turn_id if turn_ctx is not None else "unknown_turn"
            cancellation = turn_ctx.cancellation if turn_ctx is not None else None

            if principal is not None:
                owner_user_id = (
                    turn_ctx.owner_user_id
                    if turn_ctx is not None and turn_ctx.owner_user_id != "anonymous"
                    else principal.user_id
                )
                tenant_id = (
                    turn_ctx.tenant_id
                    if turn_ctx is not None and turn_ctx.tenant_id != "default"
                    else principal.tenant_id
                )
            elif turn_ctx is not None:
                owner_user_id = turn_ctx.owner_user_id
                tenant_id = turn_ctx.tenant_id
            else:
                owner_user_id = "anonymous"
                tenant_id = "default"

            req = self.create_question(
                session_id=session_id,
                turn_id=turn_id,
                question=question,
                options=options,
                allow_free_text=allow_free_text,
                multi_select=multi_select,
                owner_user_id=owner_user_id,
                tenant_id=tenant_id,
            )

            try:
                await self.register_pending(req)
                if on_question_required is not None:
                    await on_question_required(session_id, turn_id, req.to_dict())
                answer = await self.wait_for_answer(req, cancellation=cancellation)
            except BaseException:
                await self.cancel_pending(req.question_id)
                raise

            payload: dict[str, Any] = {
                "question_id": answer.question_id,
                "question": req.question,
                "selected_options": list(answer.selected_options),
                "free_text": answer.free_text,
                "answered_by": answer.answered_by,
                "timed_out": answer.timed_out,
            }
            if on_question_answered is not None:
                await on_question_answered(session_id, turn_id, payload)
            return json.dumps(payload, ensure_ascii=False)

        registry.register(
            ToolSpec(
                name="ask_user_question",
                description=(
                    "Pause the current turn and ask the user a structured clarification question "
                    "with optional selectable choices and/or free-text input."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "question": {
                            "type": "string",
                            "description": "Clear clarification question to present to the user.",
                        },
                        "options": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": (
                                "Optional list of selectable choices (strings or "
                                "{id, label, description} objects)."
                            ),
                        },
                        "allow_free_text": {
                            "type": "boolean",
                            "description": "Whether the user may provide a free-text response.",
                        },
                        "multi_select": {
                            "type": "boolean",
                            "description": "Whether multiple options can be selected simultaneously.",
                        },
                    },
                    "required": ["question"],
                },
                risk_level=RiskLevel.LOW,
                timeout_seconds=max(180.0, self.default_timeout_seconds + 30.0),
            ),
            _ask_user_question_handler,
        )


__all__ = [
    "ActiveTurnContext",
    "PendingUserQuestion",
    "QuestionAuthorizationError",
    "QuestionOption",
    "SteeringMessage",
    "TurnSteeringQueue",
    "UserQuestionAnswer",
    "UserQuestionBroker",
    "current_turn_context",
    "use_turn_context",
]
