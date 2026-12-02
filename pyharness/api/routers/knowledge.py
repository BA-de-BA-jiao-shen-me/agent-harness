from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import TYPE_CHECKING, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from pyharness.api.security_deps import SecurityDeps, extract_uploaded_file
from pyharness.rag import DocumentParseError, DocumentParser
from pyharness.runtime import ScheduledTaskSpec
from pyharness.security import Principal

if TYPE_CHECKING:
    from pyharness.api.deps import RuntimeContainer


class MemoryCreateRequest(BaseModel):
    content: str = Field(..., min_length=1)
    project_id: str = "default"
    scope: Literal["project", "global"] = "project"
    category: str = "fact"
    tags: list[str] = Field(default_factory=list)


class ScheduledTaskCreateRequest(BaseModel):
    name: str = Field(..., min_length=1)
    prompt: str = Field(..., min_length=1)
    interval_seconds: float | None = None
    cron_expr: str | None = None
    enabled: bool = True


class SkillStatusUpdateRequest(BaseModel):
    status: Literal["draft", "published", "deprecated"]


class RAGIngestRequest(BaseModel):
    source: str
    content: str
    doc_id: str | None = None
    metadata: dict[str, str] | None = None


class RAGSearchRequest(BaseModel):
    query: str
    top_k: int = 3
    mode: str = "hybrid_rerank"
    metadata_filter: dict[str, Any] | None = None


def build_knowledge_router(rt: RuntimeContainer, sec: SecurityDeps) -> APIRouter:
    router = APIRouter(tags=["knowledge-skills-and-scheduler"])

    # --- Memories ---
    @router.get("/api/v1/memories")
    async def list_memories_endpoint(
        project_id: str | None = None,
        query: str | None = None,
        top_k: int = 10,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        if query:
            items = await rt.memory_store.recall(
                query,
                tenant_id=principal.tenant_id,
                user_id=principal.user_id,
                project_id=project_id or "default",
                top_k=max(1, min(int(top_k), 50)),
            )
        else:
            items = await rt.memory_store.list_memories(
                tenant_id=principal.tenant_id,
                user_id=None if principal.is_admin else principal.user_id,
                project_id=project_id,
            )
        return {"memories": [m.model_dump() for m in items]}

    @router.post("/api/v1/memories")
    async def create_memory_endpoint(
        body: MemoryCreateRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        entry = await rt.memory_store.save(
            body.content,
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            project_id=body.project_id,
            scope=body.scope,
            category=body.category,
            tags=body.tags,
        )
        return entry.model_dump()

    @router.delete("/api/v1/memories/{memory_id}")
    async def delete_memory_endpoint(
        memory_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        try:
            deleted = await rt.memory_store.delete(
                memory_id,
                tenant_id=principal.tenant_id,
                user_id=principal.user_id,
                is_admin=principal.is_admin,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Memory '{memory_id}' not found.")
        return {"memory_id": memory_id, "deleted": True}

    # --- Skills ---
    @router.get("/api/v1/skills/readiness")
    async def skills_readiness_endpoint(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        reports = [asdict(r) for r in rt.skill_router.check_readiness(rt.tools)]
        return {
            "skills": reports,
            "invocation_stats": rt.skill_router.get_invocation_stats(),
        }

    @router.patch("/api/v1/skills/{skill_name}/status")
    async def update_skill_status_endpoint(
        skill_name: str,
        body: SkillStatusUpdateRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin(principal)
        try:
            bundle = rt.skill_router.set_status(skill_name, body.status)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await rt.control_plane_store.upsert(
            "skill_overrides",
            bundle.name,
            {"name": bundle.name, "status": bundle.status},
        )
        return {
            "name": bundle.name,
            "status": bundle.status,
            "version": bundle.version,
            "owner": bundle.owner,
            "allowed_tools": list(bundle.allowed_tools),
        }

    @router.post("/api/v1/skills/reload")
    async def reload_skills_endpoint(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin(principal)
        rt.skill_router.reload()
        return {"reloaded": True, "skills_count": len(rt.skill_router.list_skills())}

    # --- Scheduled Tasks ---
    @router.get("/api/v1/tasks/scheduled")
    async def list_scheduled_tasks(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        tenant_scope = None if principal.is_admin else principal.tenant_id
        tasks = [t.model_dump() for t in rt.scheduler.list_tasks(tenant_id=tenant_scope)]
        runs = [
            r.model_dump()
            for r in rt.scheduler.list_runs(limit=20, tenant_id=tenant_scope)
        ]
        return {"tasks": tasks, "recent_runs": runs}

    @router.post("/api/v1/tasks/scheduled")
    async def create_scheduled_task(
        body: ScheduledTaskCreateRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        spec = ScheduledTaskSpec(
            name=body.name,
            prompt=body.prompt,
            interval_seconds=body.interval_seconds,
            cron_expr=body.cron_expr,
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            roles=sorted(principal.roles),
            enabled=body.enabled,
        )
        try:
            registered = await rt.scheduler.aregister_task(spec)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return registered.model_dump()

    @router.post("/api/v1/tasks/scheduled/{task_id}/run")
    async def run_scheduled_task_now(
        task_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        spec = rt.scheduler.get_task(task_id)
        if spec is None:
            raise HTTPException(status_code=404, detail=f"Scheduled task '{task_id}' not found.")
        if not principal.is_admin and spec.tenant_id != principal.tenant_id:
            raise HTTPException(status_code=403, detail="Cross-tenant task execution denied.")
        run = await rt.scheduler.run_now(task_id)
        return run.model_dump()

    @router.delete("/api/v1/tasks/scheduled/{task_id}")
    async def delete_scheduled_task(
        task_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        spec = rt.scheduler.get_task(task_id)
        if spec is None:
            raise HTTPException(status_code=404, detail=f"Scheduled task '{task_id}' not found.")
        if not principal.is_admin and spec.tenant_id != principal.tenant_id:
            raise HTTPException(status_code=403, detail="Cross-tenant task deletion denied.")
        await rt.scheduler.adelete_task(task_id)
        return {"task_id": task_id, "deleted": True}

    # --- Multi-Format Enterprise RAG Knowledge Base ---
    @router.post("/api/v1/rag/upload")
    async def rag_upload_document(
        request: Request,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        filename, raw_bytes, extra = await extract_uploaded_file(request)
        try:
            parsed = DocumentParser.parse_bytes(raw_bytes, filename)
        except DocumentParseError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        doc_id = str(extra.get("doc_id") or "").strip() or f"doc_{uuid.uuid4().hex[:10]}"
        meta: dict[str, str] = {}
        raw_meta = extra.get("metadata")
        if isinstance(raw_meta, dict):
            meta.update({str(k): str(v) for k, v in raw_meta.items() if v is not None})
        vis = str(extra.get("visibility") or meta.get("visibility") or "").strip().lower()
        if not principal.is_admin:
            meta["tenant_id"] = principal.tenant_id
            meta.pop("visibility", None)
        else:
            if vis == "public":
                meta["visibility"] = "public"
            elif "tenant_id" not in meta:
                meta["tenant_id"] = principal.tenant_id
        meta["format"] = parsed.format

        try:
            stats = await rt.rag.ingest_markdown(
                parsed.markdown_content,
                source=parsed.filename,
                doc_id=doc_id,
                metadata=meta,
                is_admin=principal.is_admin,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {
            "doc_id": doc_id,
            "source": parsed.filename,
            "format": parsed.format,
            "char_count": parsed.char_count,
            "page_or_sheet_count": parsed.page_or_sheet_count,
            "tenant_id": meta.get("tenant_id"),
            "visibility": meta.get("visibility", "private"),
            "preview": parsed.markdown_content[:260],
            "warnings": parsed.warnings,
            **stats,
        }

    @router.get("/api/v1/rag/documents")
    async def rag_list_documents(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        docs = rt.rag.list_documents(
            tenant_id=principal.tenant_id,
            is_admin=principal.is_admin,
        )
        return {"documents": docs}

    @router.delete("/api/v1/rag/documents/{doc_id}")
    async def rag_delete_document(
        doc_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        try:
            deleted = await rt.rag.delete_document(
                doc_id,
                tenant_id=principal.tenant_id,
                is_admin=principal.is_admin,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
        return {"doc_id": doc_id, "deleted": True}

    @router.post("/api/v1/rag/ingest")
    async def rag_ingest(
        body: RAGIngestRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        meta = dict(body.metadata or {})
        if not principal.is_admin:
            meta["tenant_id"] = principal.tenant_id
            meta.pop("visibility", None)
        elif "tenant_id" not in meta and meta.get("visibility") != "public":
            meta["tenant_id"] = principal.tenant_id
        try:
            stats = await rt.rag.ingest_markdown(
                body.content,
                source=body.source,
                doc_id=body.doc_id,
                metadata=meta,
                is_admin=principal.is_admin,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"source": body.source, "tenant_id": meta.get("tenant_id"), **stats}

    @router.post("/api/v1/rag/search")
    async def rag_search(
        body: RAGSearchRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        eff_filter = dict(body.metadata_filter or {})
        if not principal.is_admin:
            eff_filter["_acl_tenant"] = principal.tenant_id
        hits = await rt.rag.search(
            body.query,
            top_k=max(1, min(int(body.top_k), 20)),
            mode=body.mode,
            metadata_filter=eff_filter or None,
        )
        return {
            "query": body.query,
            "mode": body.mode,
            "hits": [
                {
                    "citation_id": h.citation_id,
                    "source": h.source,
                    "section_path": h.section_path,
                    "score": h.score,
                    "snippet": h.child_snippet,
                    "parent_context": h.parent_context,
                }
                for h in hits
            ],
        }

    return router
