from __future__ import annotations

import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from pyharness.api.security_deps import SecurityDeps, extract_uploaded_file
from pyharness.rag import DocumentParseError, DocumentParser
from pyharness.security import Principal

if TYPE_CHECKING:
    from pyharness.api.deps import RuntimeContainer


class SessionUpdateRequest(BaseModel):
    title: str | None = None
    project_id: str | None = None


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1)
    project_id: str | None = None
    description: str = ""


class BranchCreateRequest(BaseModel):
    branch_name: str = Field(..., min_length=1)
    from_event_id: str | None = None
    switch: bool = True


class SessionForkRequest(BaseModel):
    new_session_id: str | None = None
    at_seq: int | None = None


def build_sessions_router(
    rt: RuntimeContainer,
    sec: SecurityDeps,
    *,
    default_system_prompt: str,
) -> APIRouter:
    router = APIRouter(tags=["sessions-and-projects"])

    @router.get("/api/v1/projects")
    async def list_projects(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        tenant_scope = None if principal.is_admin else principal.tenant_id
        projects = await rt.journal.list_projects(tenant_id=tenant_scope)
        items = [p.model_dump() for p in projects]
        if not any(p["project_id"] == "default" for p in items):
            items.insert(
                0,
                {
                    "project_id": "default",
                    "name": "默认企业工作区",
                    "description": "Default enterprise workspace",
                    "tenant_id": principal.tenant_id,
                    "owner_user_id": "system",
                    "created_at_ms": 0,
                },
            )
        return {"projects": items}

    @router.post("/api/v1/projects")
    async def create_project(
        body: ProjectCreateRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        pid = (body.project_id or "").strip() or f"proj_{uuid.uuid4().hex[:8]}"
        try:
            rec = await rt.journal.create_project(
                pid,
                body.name.strip(),
                description=body.description.strip(),
                tenant_id=principal.tenant_id,
                owner_user_id=principal.user_id,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return rec.model_dump()

    @router.get("/api/v1/sessions")
    async def list_sessions_endpoint(
        project_id: str | None = None,
        search: str | None = None,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        tenant_scope = None if principal.is_admin else principal.tenant_id
        owner_scope = (
            None
            if principal.has_any_role({"admin", "auditor", "approver"})
            else principal.user_id
        )
        items = await rt.journal.list_sessions_summary(
            tenant_id=tenant_scope,
            owner_user_id=owner_scope,
            project_id=project_id,
            search=search,
        )
        return {"sessions": items}

    @router.get("/api/v1/sessions/{session_id}/messages")
    async def get_session_messages(
        session_id: str,
        branch_name: str | None = None,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        record = await rt.journal.get_session(session_id)
        active_branch = branch_name or (record.active_branch if record else "main")
        msgs = await rt.journal.areconstruct_branch_messages(
            session_id, default_system_prompt, branch_name=branch_name
        )
        events = await rt.journal.areplay_session(session_id)
        last_seq = events[-1].seq if events else 0
        visible = [
            {
                "role": m.role,
                "content": m.content,
                "name": m.name,
                "tool_call_id": m.tool_call_id,
            }
            for m in (msgs or [])
            if m.role in {"user", "assistant"}
            or (m.role == "system" and m.content.startswith("[Incremental Context Summary]"))
        ]
        return {
            "session_id": session_id,
            "active_branch": active_branch,
            "last_seq": last_seq,
            "messages": visible,
        }

    @router.patch("/api/v1/sessions/{session_id}")
    async def update_session_endpoint(
        session_id: str,
        body: SessionUpdateRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=False)
        try:
            updated = await rt.journal.update_session(
                session_id,
                title=body.title,
                project_id=body.project_id,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return updated.model_dump()

    @router.delete("/api/v1/sessions/{session_id}")
    async def delete_session_endpoint(
        session_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=False)
        deleted = await rt.journal.delete_session(session_id)
        rt.session_histories.pop(session_id, None)
        rt.python_sandbox.clear_workspace(session_id)
        await rt.steering_queue.aclear_session(session_id)
        rt.subagent_manager.clear_session_histories(session_id)
        await rt.artifact_store.delete_for_session(session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
        return {"session_id": session_id, "deleted": True}

    @router.get("/api/v1/sessions/{session_id}/files")
    async def list_session_workspace_files(
        session_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        record = await rt.journal.get_session(session_id)
        target_tenant = record.tenant_id if record is not None else principal.tenant_id
        return {
            "session_id": session_id,
            "files": rt.python_sandbox.list_workspace_files(
                session_id,
                tenant_id=target_tenant,
            ),
        }

    @router.post("/api/v1/sessions/{session_id}/files")
    async def upload_session_workspace_file(
        session_id: str,
        request: Request,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        # Claim ownership atomically if session doesn't exist yet (prevents pre-creation session hijack!)
        await sec.assert_session_access(session_id, principal, claim_if_missing=True)
        filename, raw_bytes, extra = await extract_uploaded_file(request)

        ext = Path(filename).suffix.lower()
        if ext in {".csv", ".json", ".txt", ".md", ".markdown", ".log"}:
            try:
                staged_text = DocumentParser._decode_text(raw_bytes)
            except DocumentParseError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        else:
            try:
                parsed = DocumentParser.parse_bytes(raw_bytes, filename)
                staged_text = parsed.markdown_content
            except DocumentParseError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        try:
            staged = rt.python_sandbox.set_workspace_file(
                session_id,
                filename,
                staged_text,
                tenant_id=principal.tenant_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        resp: dict[str, Any] = dict(staged)
        ingest_flag = str(extra.get("ingest_to_rag", "")).strip().lower() in {"true", "1", "yes"}
        if ingest_flag:
            try:
                parsed_doc = DocumentParser.parse_bytes(raw_bytes, filename)
                meta = {"tenant_id": principal.tenant_id, "session_id": session_id}
                rag_stats = await rt.rag.ingest_markdown(
                    parsed_doc.markdown_content,
                    source=parsed_doc.filename,
                    metadata=meta,
                )
                resp["rag_stats"] = {
                    "format": parsed_doc.format,
                    "page_or_sheet_count": parsed_doc.page_or_sheet_count,
                    **rag_stats,
                }
            except (DocumentParseError, PermissionError) as exc:
                resp["rag_warning"] = str(exc)
        return resp

    @router.get("/api/v1/sessions/{session_id}/tree")
    async def get_session_tree_endpoint(
        session_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        tree = await rt.journal.get_session_tree(session_id)
        return tree.model_dump()

    @router.post("/api/v1/sessions/{session_id}/branches")
    async def create_session_branch_endpoint(
        session_id: str,
        body: BranchCreateRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=False)
        try:
            branch = await rt.journal.create_branch(
                session_id,
                body.branch_name,
                from_event_id=body.from_event_id,
                switch=body.switch,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        if body.switch:
            reconstructed = await rt.journal.areconstruct_branch_messages(
                session_id, default_system_prompt, branch_name=branch.branch_name
            )
            if reconstructed is not None:
                rt.session_histories[session_id] = reconstructed
                await rt.coordination.save_session_history(session_id, reconstructed)
            else:
                rt.session_histories.pop(session_id, None)
        return branch.model_dump()

    @router.post("/api/v1/sessions/{session_id}/branches/{branch_name}/switch")
    async def switch_session_branch_endpoint(
        session_id: str,
        branch_name: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=False)
        try:
            branch = await rt.journal.switch_branch(session_id, branch_name)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        reconstructed = await rt.journal.areconstruct_branch_messages(
            session_id, default_system_prompt, branch_name=branch.branch_name
        )
        if reconstructed is not None:
            rt.session_histories[session_id] = reconstructed
            await rt.coordination.save_session_history(session_id, reconstructed)
        else:
            rt.session_histories.pop(session_id, None)
        return branch.model_dump()

    @router.post("/api/v1/sessions/{session_id}/fork")
    async def fork_session(
        session_id: str,
        body: SessionForkRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=False)

        new_sid = body.new_session_id or f"{session_id}_fork_{uuid.uuid4().hex[:6]}"
        try:
            record, copied = await rt.journal.fork_session(
                source_session_id=session_id,
                new_session_id=new_sid,
                at_seq=body.at_seq,
                tenant_id=principal.tenant_id,
                owner_user_id=principal.user_id,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        reconstructed = await rt.journal.areconstruct_messages(new_sid, default_system_prompt)
        if reconstructed:
            rt.session_histories[new_sid] = reconstructed
            await rt.coordination.save_session_history(new_sid, reconstructed)

        forked_events = await rt.journal.areplay_session(new_sid)
        last_seq = forked_events[-1].seq if forked_events else 0
        return {
            "source_session_id": session_id,
            "new_session_id": record.session_id,
            "forked_from_seq": record.forked_from_seq,
            "copied_events": copied,
            "last_seq": last_seq,
            "tenant_id": record.tenant_id,
        }

    @router.get("/api/v1/sessions/{session_id}/audit/verify")
    async def verify_session_audit(
        session_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        res = await rt.journal.verify_audit_chain(session_id)
        return res.model_dump()

    @router.get("/api/v1/sessions/{session_id}/events")
    async def replay_events(
        session_id: str,
        after_seq: int = 0,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        events = await rt.journal.areplay_session(session_id, after_seq=after_seq)
        return {"session_id": session_id, "events": [e.model_dump() for e in events]}

    @router.get("/api/v1/sessions/{session_id}/trace/{turn_id}")
    async def get_trace(
        session_id: str,
        turn_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await sec.assert_session_access(session_id, principal, allow_missing=True)
        return await rt.journal.abuild_trace_summary(session_id, turn_id)

    return router
