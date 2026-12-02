from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, Any, AsyncGenerator, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from pyharness.api.security_deps import SecurityDeps
from pyharness.runtime import (
    AdmissionRejectedError,
    ApprovalAuthorizationError,
    ArtifactAuthorizationError,
    CancellationToken,
    EventType,
    QuestionAuthorizationError,
    TopicBlockedError,
)
from pyharness.security import Principal, QuotaExceededError, use_principal

if TYPE_CHECKING:
    from pyharness.api.deps import RuntimeContainer


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    queue_mode: Literal["reject", "steer", "followup"] = "reject"
    timezone: str | None = None
    project_id: str | None = None
    branch_name: str | None = None
    detach_on_disconnect: bool = False


class SteeringInputRequest(BaseModel):
    message: str = Field(..., min_length=1)


class QuestionAnswerRequest(BaseModel):
    selected_options: list[str] = Field(default_factory=list)
    free_text: str = ""


class ApprovalResolveRequest(BaseModel):
    approved: bool
    reviewer: str = "web_operator"
    note: str = ""


def build_chat_router(
    rt: RuntimeContainer,
    sec: SecurityDeps,
    *,
    default_system_prompt: str,
) -> APIRouter:
    router = APIRouter(tags=["chat-and-governance"])

    @router.post("/api/v1/chat/stream")
    async def chat_stream(
        req: ChatRequest,
        principal: Principal = Depends(sec.require_principal),
    ):
        await rt.startup()
        await sec.assert_session_access(req.session_id, principal, allow_missing=True)

        # 1. Pre-turn Topic Admission Guard
        try:
            rt.topic_guard.enforce(req.message, tenant_id=principal.tenant_id)
        except TopicBlockedError as exc:
            raise HTTPException(
                status_code=403,
                detail={
                    "error": "topic_blocked",
                    "rule_id": exc.rule_id,
                    "action": exc.action,
                    "reason": exc.reason,
                    "redirect_message": exc.redirect_message,
                },
            ) from exc

        # 2. Enterprise FinOps rate-limit & daily token/USD budget check
        try:
            await rt.quota_manager.check_before_turn(principal)
        except QuotaExceededError as exc:
            raise HTTPException(
                status_code=429,
                detail=exc.reason,
                headers={"Retry-After": str(exc.retry_after_seconds)},
            ) from exc

        # 3. Per-session exclusivity lock with optional Pi-style steer/followup queue modes
        lock_cm = rt.coordination.session_lock(req.session_id)
        acquired = await lock_cm.__aenter__()
        if not acquired:
            await lock_cm.__aexit__(None, None, None)
            if req.queue_mode == "steer":
                queued = await rt.steering_queue.aenqueue_steer(
                    req.session_id,
                    req.message,
                    user_id=principal.user_id,
                    tenant_id=principal.tenant_id,
                )
                return JSONResponse(
                    status_code=202,
                    content={
                        "queued": True,
                        "mode": "steer",
                        "message_id": queued.message_id,
                        "session_id": req.session_id,
                    },
                )
            if req.queue_mode == "followup":
                queued = await rt.steering_queue.aenqueue_followup(
                    req.session_id,
                    req.message,
                    user_id=principal.user_id,
                    tenant_id=principal.tenant_id,
                )
                return JSONResponse(
                    status_code=202,
                    content={
                        "queued": True,
                        "mode": "followup",
                        "message_id": queued.message_id,
                        "session_id": req.session_id,
                    },
                )
            raise HTTPException(
                status_code=409,
                detail=f"Session '{req.session_id}' already has an active turn running.",
            )

        # 4. Leak-proof setup block: guarantee lock, admission slot, subscription & cancel watcher release on error
        admission_acquired = False
        sub_queue = None
        active_registered = False
        remote_cancel_task: asyncio.Task[None] | None = None
        agent_task: asyncio.Task[Any] | None = None

        try:
            try:
                await rt.admission_controller.acquire(req.session_id, tenant_id=principal.tenant_id)
                admission_acquired = True
            except AdmissionRejectedError as exc:
                raise HTTPException(
                    status_code=exc.status_code,
                    detail=exc.reason,
                    headers={"Retry-After": str(exc.retry_after_seconds)},
                ) from exc

            await rt.journal.ensure_session(
                req.session_id,
                tenant_id=principal.tenant_id,
                owner_user_id=principal.user_id,
                project_id=req.project_id,
            )
            if req.branch_name:
                try:
                    await rt.journal.switch_branch(req.session_id, req.branch_name)
                    rt.session_histories.pop(req.session_id, None)
                except KeyError:
                    pass

            rt.idle_reaper.touch(req.session_id)
            sub_queue = rt.journal.subscribe(req.session_id)
            cancel_token = CancellationToken()
            rt.active_cancellations[req.session_id] = cancel_token
            await rt.coordination.register_active_session(req.session_id)
            active_registered = True

            async def _watch_remote_cancel() -> None:
                try:
                    reason = await rt.coordination.wait_for_cancel(req.session_id)
                    if not cancel_token.is_cancelled:
                        cancel_token.cancel(reason)
                except asyncio.CancelledError:
                    pass

            remote_cancel_task = asyncio.create_task(_watch_remote_cancel())

            turn_instructions, allowed_tools, active_skills = rt.skill_router.resolve_turn_context(
                req.message
            )

            history = None
            if not req.branch_name:
                history = await rt.coordination.get_session_history(req.session_id)
                if history is None:
                    history = rt.session_histories.get(req.session_id)
            if history is None:
                history = await rt.journal.areconstruct_messages(
                    req.session_id, default_system_prompt
                )

            async def _run_agent():
                try:
                    with use_principal(principal):
                        result = await rt.engine.run_turn(
                            session_id=req.session_id,
                            user_input=req.message,
                            history=history,
                            system_prompt=default_system_prompt,
                            cancellation=cancel_token,
                            turn_system_instructions=turn_instructions,
                            allowed_tools=allowed_tools,
                            timezone_name=req.timezone or "UTC",
                            project_id=req.project_id,
                        )
                    rt.session_histories[req.session_id] = result.messages
                    rt.idle_reaper.touch(req.session_id)
                    await rt.coordination.save_session_history(req.session_id, result.messages)
                    if result.usage.total_tokens > 0 or result.usage.estimated_cost_usd > 0:
                        await rt.quota_manager.record_usage(
                            principal=principal,
                            prompt_tokens=result.usage.prompt_tokens,
                            completion_tokens=result.usage.completion_tokens,
                            cost_usd=result.usage.estimated_cost_usd,
                        )
                    return result
                finally:
                    if remote_cancel_task is not None:
                        remote_cancel_task.cancel()
                    rt.active_cancellations.pop(req.session_id, None)
                    await rt.coordination.unregister_active_session(req.session_id)
                    await rt.admission_controller.release(
                        req.session_id, tenant_id=principal.tenant_id
                    )
                    await lock_cm.__aexit__(None, None, None)

            agent_task = asyncio.create_task(_run_agent())
        except BaseException:
            if agent_task is None:
                if remote_cancel_task is not None:
                    remote_cancel_task.cancel()
                rt.active_cancellations.pop(req.session_id, None)
                if sub_queue is not None:
                    rt.journal.unsubscribe(req.session_id, sub_queue)
                if active_registered:
                    await rt.coordination.unregister_active_session(req.session_id)
                if admission_acquired:
                    await rt.admission_controller.release(
                        req.session_id, tenant_id=principal.tenant_id
                    )
                await lock_cm.__aexit__(None, None, None)
            raise

        async def event_generator() -> AsyncGenerator[str, None]:
            try:
                if active_skills:
                    meta_evt = {
                        "event_type": "skills_activated",
                        "payload": {
                            "skills": [s.name for s in active_skills],
                            "allowed_tools": sorted(allowed_tools) if allowed_tools else [],
                        },
                    }
                    yield f"event: skills_activated\ndata: {json.dumps(meta_evt, ensure_ascii=False)}\n\n"

                while True:
                    try:
                        evt = await asyncio.wait_for(sub_queue.get(), timeout=0.25)
                        data_str = evt.model_dump_json()
                        yield f"id: {evt.seq}\nevent: {evt.event_type.value}\ndata: {data_str}\n\n"
                        if evt.event_type in (EventType.TURN_COMPLETE, EventType.TURN_CANCELLED):
                            break
                    except asyncio.TimeoutError:
                        if agent_task.done():
                            while not sub_queue.empty():
                                evt = sub_queue.get_nowait()
                                yield f"id: {evt.seq}\nevent: {evt.event_type.value}\ndata: {evt.model_dump_json()}\n\n"
                            if not agent_task.cancelled():
                                exc = agent_task.exception()
                                if exc is not None:
                                    err_payload = {
                                        "event_type": "error",
                                        "payload": {"error": str(exc)},
                                    }
                                    yield f"event: error\ndata: {json.dumps(err_payload, ensure_ascii=False)}\n\n"
                            break
            finally:
                rt.journal.unsubscribe(req.session_id, sub_queue)
                if not agent_task.done() and not req.detach_on_disconnect:
                    cancel_token.cancel("client_disconnected")

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @router.post("/api/v1/sessions/{session_id}/steer")
    async def steer_session(
        session_id: str,
        body: SteeringInputRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, claim_if_missing=True)
        msg = await rt.steering_queue.aenqueue_steer(
            session_id,
            body.message,
            user_id=principal.user_id,
            tenant_id=principal.tenant_id,
        )
        return {
            "session_id": session_id,
            "queued": True,
            "kind": "steer",
            "message_id": msg.message_id,
            "pending": await rt.steering_queue.apeek_counts(session_id),
        }

    @router.post("/api/v1/sessions/{session_id}/followup")
    async def followup_session(
        session_id: str,
        body: SteeringInputRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, claim_if_missing=True)
        msg = await rt.steering_queue.aenqueue_followup(
            session_id,
            body.message,
            user_id=principal.user_id,
            tenant_id=principal.tenant_id,
        )
        return {
            "session_id": session_id,
            "queued": True,
            "kind": "followup",
            "message_id": msg.message_id,
            "pending": await rt.steering_queue.apeek_counts(session_id),
        }

    @router.get("/api/v1/sessions/{session_id}/questions")
    async def list_session_questions(
        session_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        pending = await rt.question_broker.list_pending_async(
            session_id=session_id,
            tenant_id=principal.tenant_id,
            is_admin=principal.is_admin,
        )
        return {"session_id": session_id, "pending": pending}

    @router.post("/api/v1/sessions/{session_id}/questions/{question_id}/answer")
    async def answer_session_question(
        session_id: str,
        question_id: str,
        body: QuestionAnswerRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        try:
            ok = await rt.question_broker.asubmit_answer(
                question_id,
                selected_options=body.selected_options,
                free_text=body.free_text,
                principal=principal,
            )
        except QuestionAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not ok:
            raise HTTPException(
                status_code=404,
                detail=f"Pending question '{question_id}' not found or already resolved.",
            )
        return {
            "session_id": session_id,
            "question_id": question_id,
            "answered": True,
            "answered_by": principal.user_id,
        }

    @router.get("/api/v1/sessions/{session_id}/artifacts")
    async def list_session_artifacts(
        session_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        records = await rt.artifact_store.list_for_session(
            session_id,
            tenant_id=principal.tenant_id,
            is_admin=principal.is_admin,
        )
        return {
            "session_id": session_id,
            "artifacts": [r.model_dump() for r in records],
        }

    @router.get("/api/v1/artifacts/{artifact_id}")
    async def read_artifact_endpoint(
        artifact_id: str,
        offset: int = 0,
        limit: int = 4000,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        bounded_limit = max(1, min(int(limit), 32000))
        try:
            rec, chunk, has_more = await rt.artifact_store.read_slice(
                artifact_id,
                offset=offset,
                limit=bounded_limit,
                tenant_id=principal.tenant_id,
                is_admin=principal.is_admin,
            )
        except ArtifactAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "artifact_id": rec.artifact_id,
            "session_id": rec.session_id,
            "tool_name": rec.tool_name,
            "offset": max(0, int(offset)),
            "limit": bounded_limit,
            "total_chars": rec.char_count,
            "has_more": has_more,
            "storage_uri": rec.storage_uri,
            "content": chunk,
        }

    @router.get("/api/v1/sessions/{session_id}/stream")
    async def reconnect_session_stream(
        session_id: str,
        request: Request,
        after_seq: int = 0,
        follow: bool = True,
        principal: Principal = Depends(sec.require_principal),
    ) -> StreamingResponse:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=True)

        last_evt_hdr = request.headers.get("last-event-id", "").strip()
        effective_after = after_seq
        if last_evt_hdr.isdigit():
            effective_after = max(effective_after, int(last_evt_hdr))

        async def _resume_gen() -> AsyncGenerator[str, None]:
            async for evt in rt.journal.stream_live_events(
                session_id=session_id,
                after_seq=effective_after,
                follow_if_active=follow,
            ):
                yield f"id: {evt.seq}\nevent: {evt.event_type.value}\ndata: {evt.model_dump_json()}\n\n"

        return StreamingResponse(
            _resume_gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @router.post("/api/v1/sessions/{session_id}/cancel")
    async def cancel_session(
        session_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        token = rt.active_cancellations.get(session_id)
        local_cancelled = False
        if token is not None:
            token.cancel("user_cancelled_via_api")
            local_cancelled = True
        dist_cancelled = await rt.coordination.publish_cancel(session_id, "user_cancelled_via_api")
        if not local_cancelled and not dist_cancelled:
            return {"session_id": session_id, "cancelled": False, "detail": "No active turn running."}
        return {"session_id": session_id, "cancelled": True}

    @router.get("/api/v1/approvals")
    async def list_approvals(
        session_id: str | None = None,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        tenant_scope = None if principal.is_admin else principal.tenant_id
        pending = await rt.approval_broker.list_pending_async(
            session_id=session_id,
            tenant_id=tenant_scope,
        )
        return {"pending": pending}

    @router.post("/api/v1/approvals/{approval_id}/resolve")
    async def resolve_approval(
        approval_id: str,
        body: ApprovalResolveRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        try:
            ok = await rt.approval_broker.aresolve(
                approval_id=approval_id,
                approved=body.approved,
                reviewer=body.reviewer,
                note=body.note,
                reviewer_principal=principal,
            )
        except ApprovalAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not ok:
            raise HTTPException(status_code=404, detail=f"Pending approval '{approval_id}' not found.")
        eff_reviewer = (
            body.reviewer
            if principal.auth_method == "dev_anonymous"
            else principal.user_id
        )
        return {
            "approval_id": approval_id,
            "approved": body.approved,
            "reviewer": eff_reviewer,
            "resolved": True,
        }

    return router
