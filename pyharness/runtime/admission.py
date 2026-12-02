from __future__ import annotations

import asyncio
import inspect
import logging
import re
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any, AsyncIterator, Callable, Iterable, Literal

import yaml
from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)


class AdmissionRejectedError(RuntimeError):
    """Raised when a session turn is rejected due to global or per-tenant concurrency limits."""

    def __init__(
        self,
        reason: str,
        retry_after_seconds: int = 5,
        status_code: int = 503,
    ) -> None:
        self.reason = reason
        self.retry_after_seconds = int(retry_after_seconds)
        self.status_code = int(status_code)
        super().__init__(reason)


class TopicBlockedError(PermissionError):
    """Raised when an incoming message is blocked or redirected by `TopicAdmissionGuard`."""

    def __init__(
        self,
        rule_id: str,
        action: str,
        reason: str = "",
        redirect_message: str = "",
    ) -> None:
        self.rule_id = rule_id
        self.action = action
        self.reason = reason
        self.redirect_message = redirect_message
        message = reason or redirect_message or f"Topic {action}ed by rule '{rule_id}'."
        super().__init__(message)


class SessionAdmissionController:
    """
    Fail-fast concurrency admission controller for agent turns (inspired by MOVO session-admission.mjs).

    Enforces global and per-tenant active turn caps without unbounded queueing, returning
    `AdmissionRejectedError` (HTTP 503 + Retry-After semantics) immediately under saturation.
    Supports optional `coordination` backend for cross-Pod concurrency caps.
    """

    def __init__(
        self,
        max_global_active_turns: int = 64,
        max_tenant_active_turns: int = 16,
        retry_after_seconds: int = 5,
        coordination: Any | None = None,
        slot_ttl_seconds: int = 300,
    ) -> None:
        if max_global_active_turns < 0:
            raise ValueError("max_global_active_turns must be >= 0.")
        if max_tenant_active_turns < 0:
            raise ValueError("max_tenant_active_turns must be >= 0.")
        if retry_after_seconds < 0:
            raise ValueError("retry_after_seconds must be >= 0.")

        self.max_global_active_turns = int(max_global_active_turns)
        self.max_tenant_active_turns = int(max_tenant_active_turns)
        self.retry_after_seconds = int(retry_after_seconds)
        self._coordination = coordination
        self.slot_ttl_seconds = max(10, int(slot_ttl_seconds))

        self._active_global: int = 0
        self._active_by_tenant: dict[str, int] = {}
        self._active_sessions: set[str] = set()
        self._session_turn_counts: dict[str, int] = {}
        self._slot_counts: dict[tuple[str, str], int] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _shared_coord_state(coord: Any) -> dict[str, Any]:
        state = getattr(coord, "_pyharness_admission_state", None)
        if state is None:
            state = {"lock": asyncio.Lock(), "global": 0, "by_tenant": {}}
            setattr(coord, "_pyharness_admission_state", state)
        return state

    @staticmethod
    async def _redis_incr(redis: Any, key: str, ttl_seconds: int) -> int:
        if hasattr(redis, "incr"):
            val = int(await redis.incr(key))
            if hasattr(redis, "expire"):
                await redis.expire(key, ttl_seconds)
            return val
        raw = await redis.get(key)
        val = int(raw or 0) + 1
        await redis.set(key, str(val), ex=ttl_seconds)
        return val

    @staticmethod
    async def _redis_decr_floor_zero(redis: Any, key: str, ttl_seconds: int) -> None:
        if hasattr(redis, "decr"):
            val = int(await redis.decr(key))
            if val <= 0:
                await redis.delete(key)
            return
        raw = await redis.get(key)
        val = max(0, int(raw or 0) - 1)
        if val <= 0:
            await redis.delete(key)
        else:
            await redis.set(key, str(val), ex=ttl_seconds)

    async def _acquire_distributed(self, session_id: str, norm_tenant: str) -> None:
        coord = self._coordination
        if coord is None:
            return

        # 1. Native CoordinationBackend admission method (if exposed)
        if callable(getattr(coord, "acquire_admission_slot", None)):
            res = await coord.acquire_admission_slot(
                session_id=session_id,
                tenant_id=norm_tenant,
                max_global=self.max_global_active_turns,
                max_tenant=self.max_tenant_active_turns,
                ttl_seconds=self.slot_ttl_seconds,
            )
            if isinstance(res, tuple):
                ok, reason = bool(res[0]), str(res[1] or "")
            else:
                ok, reason = bool(res), ""
            if not ok:
                raise AdmissionRejectedError(
                    reason=reason or "Distributed active turn limit reached.",
                    retry_after_seconds=self.retry_after_seconds,
                    status_code=503,
                )
            return

        # 2. RedisCoordinationBackend atomic counter fallback
        redis = getattr(coord, "_redis", None)
        if redis is not None:
            gkey = (
                coord._k("admission:global")
                if callable(getattr(coord, "_k", None))
                else "pyharness:admission:global"
            )
            tkey = (
                coord._k(f"admission:tenant:{norm_tenant}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:admission:tenant:{norm_tenant}"
            )
            g_count = await self._redis_incr(redis, gkey, self.slot_ttl_seconds)
            if g_count > self.max_global_active_turns:
                await self._redis_decr_floor_zero(redis, gkey, self.slot_ttl_seconds)
                raise AdmissionRejectedError(
                    reason=(
                        f"Global active turn limit reached "
                        f"({self.max_global_active_turns}/{self.max_global_active_turns})."
                    ),
                    retry_after_seconds=self.retry_after_seconds,
                    status_code=503,
                )
            t_count = await self._redis_incr(redis, tkey, self.slot_ttl_seconds)
            if t_count > self.max_tenant_active_turns:
                await self._redis_decr_floor_zero(redis, tkey, self.slot_ttl_seconds)
                await self._redis_decr_floor_zero(redis, gkey, self.slot_ttl_seconds)
                raise AdmissionRejectedError(
                    reason=(
                        f"Tenant '{norm_tenant}' active turn limit reached "
                        f"({self.max_tenant_active_turns}/{self.max_tenant_active_turns})."
                    ),
                    retry_after_seconds=self.retry_after_seconds,
                    status_code=503,
                )
            return

        # 3. Shared InMemoryCoordinationBackend fallback
        state = self._shared_coord_state(coord)
        async with state["lock"]:
            if state["global"] >= self.max_global_active_turns:
                raise AdmissionRejectedError(
                    reason=(
                        f"Global active turn limit reached "
                        f"({state['global']}/{self.max_global_active_turns})."
                    ),
                    retry_after_seconds=self.retry_after_seconds,
                    status_code=503,
                )
            t_cur = state["by_tenant"].get(norm_tenant, 0)
            if t_cur >= self.max_tenant_active_turns:
                raise AdmissionRejectedError(
                    reason=(
                        f"Tenant '{norm_tenant}' active turn limit reached "
                        f"({t_cur}/{self.max_tenant_active_turns})."
                    ),
                    retry_after_seconds=self.retry_after_seconds,
                    status_code=503,
                )
            state["global"] += 1
            state["by_tenant"][norm_tenant] = t_cur + 1

    async def _release_distributed(self, session_id: str, norm_tenant: str) -> None:
        coord = self._coordination
        if coord is None:
            return
        if callable(getattr(coord, "release_admission_slot", None)):
            await coord.release_admission_slot(
                session_id=session_id,
                tenant_id=norm_tenant,
            )
            return
        redis = getattr(coord, "_redis", None)
        if redis is not None:
            gkey = (
                coord._k("admission:global")
                if callable(getattr(coord, "_k", None))
                else "pyharness:admission:global"
            )
            tkey = (
                coord._k(f"admission:tenant:{norm_tenant}")
                if callable(getattr(coord, "_k", None))
                else f"pyharness:admission:tenant:{norm_tenant}"
            )
            await self._redis_decr_floor_zero(redis, tkey, self.slot_ttl_seconds)
            await self._redis_decr_floor_zero(redis, gkey, self.slot_ttl_seconds)
            return
        state = self._shared_coord_state(coord)
        async with state["lock"]:
            if state["global"] > 0:
                state["global"] -= 1
            t_cur = state["by_tenant"].get(norm_tenant, 0)
            if t_cur <= 1:
                state["by_tenant"].pop(norm_tenant, None)
            else:
                state["by_tenant"][norm_tenant] = t_cur - 1

    async def acquire(self, session_id: str, tenant_id: str = "default") -> None:
        """Reserve an active turn slot for `(session_id, tenant_id)` or fail fast."""
        norm_tenant = tenant_id or "default"
        async with self._lock:
            if self._active_global >= self.max_global_active_turns:
                raise AdmissionRejectedError(
                    reason=(
                        f"Global active turn limit reached "
                        f"({self._active_global}/{self.max_global_active_turns})."
                    ),
                    retry_after_seconds=self.retry_after_seconds,
                    status_code=503,
                )

            tenant_active = self._active_by_tenant.get(norm_tenant, 0)
            if tenant_active >= self.max_tenant_active_turns:
                raise AdmissionRejectedError(
                    reason=(
                        f"Tenant '{norm_tenant}' active turn limit reached "
                        f"({tenant_active}/{self.max_tenant_active_turns})."
                    ),
                    retry_after_seconds=self.retry_after_seconds,
                    status_code=503,
                )

            if self._coordination is not None:
                await self._acquire_distributed(session_id, norm_tenant)

            self._active_global += 1
            self._active_by_tenant[norm_tenant] = tenant_active + 1
            self._session_turn_counts[session_id] = (
                self._session_turn_counts.get(session_id, 0) + 1
            )
            slot = (session_id, norm_tenant)
            self._slot_counts[slot] = self._slot_counts.get(slot, 0) + 1
            self._active_sessions.add(session_id)

    async def release(self, session_id: str, tenant_id: str = "default") -> None:
        """Release a previously acquired turn slot; idempotent if already released."""
        norm_tenant = tenant_id or "default"
        slot = (session_id, norm_tenant)
        should_release_dist = False
        async with self._lock:
            slot_count = self._slot_counts.get(slot, 0)
            if slot_count <= 0:
                return

            if slot_count == 1:
                self._slot_counts.pop(slot, None)
            else:
                self._slot_counts[slot] = slot_count - 1

            if self._active_global > 0:
                self._active_global -= 1

            tenant_active = self._active_by_tenant.get(norm_tenant, 0)
            if tenant_active <= 1:
                self._active_by_tenant.pop(norm_tenant, None)
            else:
                self._active_by_tenant[norm_tenant] = tenant_active - 1

            session_turns = self._session_turn_counts.get(session_id, 0)
            if session_turns <= 1:
                self._session_turn_counts.pop(session_id, None)
                self._active_sessions.discard(session_id)
            else:
                self._session_turn_counts[session_id] = session_turns - 1
            should_release_dist = self._coordination is not None

        if should_release_dist:
            try:
                await self._release_distributed(session_id, norm_tenant)
            except Exception as exc:
                logger.warning(
                    "Failed to release distributed admission slot for session '%s': %s",
                    session_id,
                    exc,
                )

    @asynccontextmanager
    async def admit(
        self, session_id: str, tenant_id: str = "default"
    ) -> AsyncIterator[None]:
        """Async context manager that acquires a turn slot on entry and always releases on exit."""
        await self.acquire(session_id, tenant_id=tenant_id)
        try:
            yield
        finally:
            await self.release(session_id, tenant_id=tenant_id)

    def active_sessions(self) -> set[str]:
        """Return a snapshot of currently active session IDs."""
        return set(self._active_sessions)

    def stats(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of admission controller utilization."""
        return {
            "active_global": self._active_global,
            "max_global_active_turns": self.max_global_active_turns,
            "active_by_tenant": dict(self._active_by_tenant),
            "max_tenant_active_turns": self.max_tenant_active_turns,
            "active_sessions": sorted(self._active_sessions),
            "retry_after_seconds": self.retry_after_seconds,
        }


class TopicAdmissionRule(BaseModel):
    """Declarative topic admission rule supporting keyword substrings and regex matching."""

    rule_id: str
    action: Literal["allow", "block", "redirect"] = "block"
    keywords: list[str] = Field(default_factory=list)
    regex: str | None = None
    tenants: list[str] = Field(default_factory=list)
    reason: str = ""
    redirect_message: str = ""
    enabled: bool = True

    @field_validator("regex")
    @classmethod
    def _validate_regex(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return value
        try:
            re.compile(value, re.IGNORECASE | re.DOTALL)
        except re.error as exc:
            raise ValueError(f"Invalid regex pattern {value!r}: {exc}") from exc
        return value


class TopicAdmissionDecision(BaseModel):
    """Decision returned by `TopicAdmissionGuard.evaluate()`."""

    allowed: bool
    action: str = "allow"
    rule_id: str | None = None
    reason: str = ""
    redirect_message: str = ""


@lru_cache(maxsize=512)
def _compile_regex(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE | re.DOTALL)


class TopicAdmissionGuard:
    """
    Pre-turn topic admission filter (inspired by MOVO topic_admission).

    Evaluates enabled rules matching the caller's tenant using case-insensitive keyword
    substring or regex matching. Precedence: explicit `allow` rules first, then
    `block`/`redirect` rules.
    """

    def __init__(self, rules: list[TopicAdmissionRule] | None = None) -> None:
        self.rules: list[TopicAdmissionRule] = list(rules or [])

    @classmethod
    def from_yaml(cls, path: str | Path) -> TopicAdmissionGuard:
        """Load topic admission rules from a UTF-8 YAML file."""
        rule_path = Path(path)
        raw_text = rule_path.read_text(encoding="utf-8")
        data = yaml.safe_load(raw_text)
        if data is None:
            return cls(rules=[])
        if isinstance(data, list):
            raw_rules = data
        elif isinstance(data, dict):
            raw_rules = data.get("rules", [])
            if not isinstance(raw_rules, list):
                raise ValueError(
                    f"Topic admission file {rule_path} 'rules' field must be a list."
                )
        else:
            raise ValueError(
                f"Topic admission file {rule_path} must contain a YAML mapping or list."
            )
        rules = [TopicAdmissionRule.model_validate(item) for item in raw_rules]
        return cls(rules=rules)

    @staticmethod
    def _rule_matches(
        rule: TopicAdmissionRule,
        message: str,
        lowered_message: str,
        tenant_id: str,
    ) -> bool:
        if not rule.enabled:
            return False
        if rule.tenants and tenant_id not in rule.tenants and "*" not in rule.tenants:
            return False

        matched_keyword = any(
            kw and kw.lower() in lowered_message for kw in rule.keywords
        )
        if matched_keyword:
            return True

        if rule.regex:
            if _compile_regex(rule.regex).search(message) is not None:
                return True

        return False

    def evaluate(
        self, message: str, *, tenant_id: str = "default"
    ) -> TopicAdmissionDecision:
        """Evaluate all enabled rules for `tenant_id`; explicit `allow` takes precedence."""
        text = message if isinstance(message, str) else str(message)
        lowered = text.lower()
        norm_tenant = tenant_id or "default"

        first_deny_rule: TopicAdmissionRule | None = None

        for rule in self.rules:
            if not self._rule_matches(rule, text, lowered, norm_tenant):
                continue

            if rule.action == "allow":
                return TopicAdmissionDecision(
                    allowed=True,
                    action="allow",
                    rule_id=rule.rule_id,
                    reason=rule.reason,
                    redirect_message="",
                )

            if first_deny_rule is None:
                first_deny_rule = rule

        if first_deny_rule is not None:
            return TopicAdmissionDecision(
                allowed=False,
                action=first_deny_rule.action,
                rule_id=first_deny_rule.rule_id,
                reason=first_deny_rule.reason,
                redirect_message=first_deny_rule.redirect_message,
            )

        return TopicAdmissionDecision(
            allowed=True,
            action="allow",
            rule_id=None,
            reason="",
            redirect_message="",
        )

    def enforce(
        self, message: str, *, tenant_id: str = "default"
    ) -> TopicAdmissionDecision:
        """Evaluate topic admission and raise `TopicBlockedError` if not allowed."""
        decision = self.evaluate(message, tenant_id=tenant_id)
        if not decision.allowed:
            raise TopicBlockedError(
                rule_id=decision.rule_id or "",
                action=decision.action,
                reason=decision.reason,
                redirect_message=decision.redirect_message,
            )
        return decision


class RuntimeIdleReaper:
    """
    Periodic background idle state reaper (inspired by MOVO runtime-idle-reaper.mjs).

    Evicts inactive session histories, stale steering queues, and expired/revoked
    credential relay leases while never evicting currently active sessions. Safe to
    register `stop()` directly with `PluginContext.effect()`.
    """

    def __init__(
        self,
        session_histories: dict[str, Any],
        *,
        idle_ttl_seconds: float = 1800.0,
        sweep_interval_seconds: float = 60.0,
        steering_queue: Any | None = None,
        credential_relay: Any | None = None,
        active_sessions_getter: Callable[[], set[str]] | None = None,
        on_evict_session: Callable[[str], Any] | Iterable[Callable[[str], Any]] | None = None,
    ) -> None:
        self._session_histories = session_histories
        self.idle_ttl_seconds = float(idle_ttl_seconds)
        self.sweep_interval_seconds = float(sweep_interval_seconds)
        self._steering_queue = steering_queue
        self._credential_relay = credential_relay
        self._active_sessions_getter = active_sessions_getter

        self._on_evict_callbacks: list[Callable[[str], Any]] = []
        if on_evict_session is not None:
            if callable(on_evict_session):
                self._on_evict_callbacks.append(on_evict_session)
            else:
                for cb in on_evict_session:
                    if callable(cb):
                        self._on_evict_callbacks.append(cb)

        self._last_touched: dict[str, float] = {}
        self._task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None
        self._cleanup_tasks: set[asyncio.Task[Any]] = set()

    def add_eviction_callback(
        self, callback: Callable[[str], Any]
    ) -> Callable[[], None]:
        """Register an additional sync/async per-session eviction callback and return a disposer."""
        self._on_evict_callbacks.append(callback)

        def _dispose() -> None:
            if callback in self._on_evict_callbacks:
                self._on_evict_callbacks.remove(callback)

        return _dispose

    def _run_eviction_callbacks(self, session_id: str) -> None:
        for cb in list(self._on_evict_callbacks):
            try:
                res = cb(session_id)
                if inspect.isawaitable(res):
                    try:
                        loop = asyncio.get_running_loop()
                    except RuntimeError:
                        asyncio.run(res)
                    else:
                        task = loop.create_task(res)
                        self._cleanup_tasks.add(task)
                        task.add_done_callback(self._cleanup_tasks.discard)
            except Exception:
                logger.warning(
                    "RuntimeIdleReaper eviction callback failed for session '%s'.",
                    session_id,
                    exc_info=True,
                )

    @property
    def is_running(self) -> bool:
        """Return True if the background sweep task is currently active."""
        return self._task is not None and not self._task.done()

    def touch(self, session_id: str, now: float | None = None) -> None:
        """Record recent activity for `session_id` to reset its idle expiration clock."""
        self._last_touched[session_id] = (
            time.time() if now is None else float(now)
        )

    def reap_once(self, now: float | None = None) -> dict[str, int]:
        """Run a single synchronous eviction sweep across histories, steering, leases, and callbacks."""
        current_time = time.time() if now is None else float(now)
        active: set[str] = (
            set(self._active_sessions_getter())
            if self._active_sessions_getter is not None
            else set()
        )

        evicted_sids: list[str] = []
        sessions_evicted = 0
        for sid in list(self._session_histories.keys()):
            if sid not in self._last_touched:
                self._last_touched[sid] = current_time
            if sid in active:
                continue
            if (current_time - self._last_touched[sid]) >= self.idle_ttl_seconds:
                self._session_histories.pop(sid, None)
                self._last_touched.pop(sid, None)
                sessions_evicted += 1
                evicted_sids.append(sid)

        # Clean up orphaned touch entries no longer present in session_histories
        for sid in list(self._last_touched.keys()):
            if sid not in self._session_histories and sid not in active:
                if (current_time - self._last_touched[sid]) >= self.idle_ttl_seconds:
                    self._last_touched.pop(sid, None)
                    evicted_sids.append(sid)

        for sid in evicted_sids:
            self._run_eviction_callbacks(sid)

        steering_evicted = 0
        if self._steering_queue is not None:
            evict_fn = getattr(self._steering_queue, "evict_idle", None)
            if callable(evict_fn):
                result = evict_fn(self.idle_ttl_seconds, active_sessions=active)
                if isinstance(result, int):
                    steering_evicted = result

        leases_evicted = 0
        if self._credential_relay is not None:
            reap_fn = getattr(self._credential_relay, "reap_expired", None)
            if callable(reap_fn):
                result = reap_fn(now=current_time)
                if isinstance(result, int):
                    leases_evicted = result

        return {
            "sessions_evicted": sessions_evicted,
            "steering_evicted": steering_evicted,
            "leases_evicted": leases_evicted,
        }

    async def _sweep_loop(self) -> None:
        stop_event = self._stop_event
        if stop_event is None:
            return
        interval = max(0.001, float(self.sweep_interval_seconds))
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
                break
            except asyncio.TimeoutError:
                pass
            try:
                self.reap_once()
            except Exception:
                logger.exception("RuntimeIdleReaper sweep encountered an error.")

    def start(self) -> None:
        """Start the background asyncio sweep loop (idempotent if already running)."""
        if self._task is not None and not self._task.done():
            return
        loop = asyncio.get_running_loop()
        self._stop_event = asyncio.Event()
        self._task = loop.create_task(
            self._sweep_loop(),
            name="pyharness-runtime-idle-reaper",
        )

    async def stop(self) -> None:
        """Stop and await the background sweep loop (idempotent; safe for `PluginContext.effect`)."""
        if self._stop_event is not None:
            self._stop_event.set()
        task = self._task
        self._task = None
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        if self._cleanup_tasks:
            pending = list(self._cleanup_tasks)
            self._cleanup_tasks.clear()
            await asyncio.gather(*pending, return_exceptions=True)
        self._stop_event = None


__all__ = [
    "AdmissionRejectedError",
    "TopicBlockedError",
    "SessionAdmissionController",
    "TopicAdmissionRule",
    "TopicAdmissionDecision",
    "TopicAdmissionGuard",
    "RuntimeIdleReaper",
]
