from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from pyharness.api.routers.auth import APP_VERSION
from pyharness.api.security_deps import SecurityDeps
from pyharness.runtime import ModelRouterLLMClient, TopicAdmissionRule
from pyharness.security import CredentialTarget, PolicyRule, Principal

if TYPE_CHECKING:
    from pyharness.api.deps import RuntimeContainer


class MCPServerRegisterRequest(BaseModel):
    name: str = Field(..., min_length=1)
    http_endpoint: str = Field(..., min_length=1)
    namespace_prefix: str | None = None
    headers: dict[str, str] | None = None
    bearer_token: str | None = None
    allow_private_ips: bool = False


class CredentialTargetCreateRequest(BaseModel):
    name: str = Field(..., min_length=1)
    secret_value: str = Field(..., min_length=1)
    allowed_hosts: list[str] = Field(default_factory=list)
    inject_header: str = "Authorization"
    inject_prefix: str = "Bearer "
    tenant_id: str | None = None
    allow_private_ips: bool = False
    allow_http: bool = False


def build_admin_router(rt: RuntimeContainer, sec: SecurityDeps) -> APIRouter:
    router = APIRouter(tags=["admin-control-plane"])

    @router.get("/api/v1/admin/overview")
    async def admin_overview(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin_or_auditor(principal)
        scoped_tenant = None if principal.is_admin else principal.tenant_id
        sessions = await rt.journal.list_sessions_summary(tenant_id=scoped_tenant)
        docs = rt.rag.list_documents(tenant_id=principal.tenant_id, is_admin=principal.is_admin)
        pending_approvals = await rt.approval_broker.list_pending_async(tenant_id=scoped_tenant)
        usage_summary = await rt.quota_manager.get_usage_report(tenant_id=scoped_tenant)
        return {
            "version": APP_VERSION,
            "profile": rt.profile,
            "auth_mode": rt.auth_manager.mode,
            "enforce_four_eyes": rt.approval_broker.enforce_four_eyes,
            "journal_backend": rt.journal.backend_name,
            "artifact_store": rt.artifact_store.store_name,
            "vector_store": rt.rag.dense.store_name,
            "sandbox_provider": rt.python_sandbox.provider.provider_name,
            "mounted_plugins": rt.plugin_context.mounted_plugins(),
            "sessions_count": len(sessions),
            "documents_count": len(docs),
            "tools_count": len(rt.tools.list_specs()),
            "skills_count": len(rt.skill_router.list_skills()),
            "pending_approvals_count": len(pending_approvals),
            "scheduled_tasks_count": len(rt.scheduler.list_tasks(tenant_id=scoped_tenant)),
            "credential_targets_count": len(rt.credential_relay.list_targets()),
            "model_routes": (
                rt.llm.route_health() if isinstance(rt.llm, ModelRouterLLMClient) else []
            ),
            "usage_summary": usage_summary,
        }

    @router.get("/api/v1/admin/usage")
    async def admin_usage_report(
        tenant_id: str | None = None,
        date: str | None = None,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        sec.require_admin_or_auditor(principal)
        scoped_tenant = tenant_id if principal.is_admin else principal.tenant_id
        return await rt.quota_manager.get_usage_report(tenant_id=scoped_tenant, date_str=date)

    @router.get("/api/v1/admin/tools")
    async def admin_list_tools(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        return {
            "tools": [
                {
                    "name": spec.name,
                    "description": spec.description,
                    "risk_level": spec.risk_level.value,
                    "timeout_seconds": spec.timeout_seconds,
                    "parameters": spec.parameters,
                }
                for spec in rt.tools.list_specs()
            ]
        }

    @router.get("/api/v1/admin/policies")
    async def admin_list_policies(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin_or_auditor(principal)
        return {
            "default_action": rt.policy_engine.default_action.value,
            "rules": rt.policy_engine.list_rules(),
        }

    @router.post("/api/v1/admin/policies/rules")
    async def admin_add_policy_rule(
        rule: PolicyRule,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin(principal)
        saved = rt.policy_engine.add_rule(rule)
        dumped = saved.model_dump(mode="json")
        await rt.control_plane_store.upsert("policy_rules", saved.id, dumped)
        return {"rule": dumped}

    @router.delete("/api/v1/admin/policies/rules/{rule_id}")
    async def admin_delete_policy_rule(
        rule_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin(principal)
        if not rt.policy_engine.remove_rule(rule_id):
            raise HTTPException(status_code=404, detail=f"Policy rule '{rule_id}' not found.")
        await rt.control_plane_store.delete("policy_rules", rule_id)
        return {"rule_id": rule_id, "deleted": True}

    @router.get("/api/v1/admin/topics")
    async def admin_list_topics(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin_or_auditor(principal)
        return {"rules": [r.model_dump(mode="json") for r in rt.topic_guard.rules]}

    @router.post("/api/v1/admin/topics")
    async def admin_add_topic_rule(
        rule: TopicAdmissionRule,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin(principal)
        dumped = rule.model_dump(mode="json")
        replaced = False
        for idx, existing in enumerate(rt.topic_guard.rules):
            if existing.rule_id == rule.rule_id:
                rt.topic_guard.rules[idx] = rule
                replaced = True
                break
        if not replaced:
            rt.topic_guard.rules.append(rule)
        await rt.control_plane_store.upsert("topic_rules", rule.rule_id, dumped)
        return {"rule": dumped}

    @router.delete("/api/v1/admin/topics/{rule_id}")
    async def admin_delete_topic_rule(
        rule_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin(principal)
        before = len(rt.topic_guard.rules)
        rt.topic_guard.rules = [r for r in rt.topic_guard.rules if r.rule_id != rule_id]
        if len(rt.topic_guard.rules) == before:
            raise HTTPException(status_code=404, detail=f"Topic rule '{rule_id}' not found.")
        await rt.control_plane_store.delete("topic_rules", rule_id)
        return {"rule_id": rule_id, "deleted": True}

    @router.get("/api/v1/admin/mcp/servers")
    async def admin_list_mcp_servers(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin_or_auditor(principal)
        return {"servers": list(rt.mcp_servers_catalog.values())}

    @router.post("/api/v1/admin/mcp/servers")
    async def admin_register_mcp_server(
        body: MCPServerRegisterRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin(principal)
        try:
            entry = await rt.register_http_mcp_server(
                name=body.name,
                http_endpoint=body.http_endpoint,
                namespace_prefix=body.namespace_prefix,
                headers=body.headers,
                bearer_token=body.bearer_token,
                allow_private_ips=body.allow_private_ips,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Failed to connect MCP server: {exc}") from exc
        await rt.control_plane_store.upsert(
            "mcp_servers",
            entry["name"],
            {
                "name": entry["name"],
                "http_endpoint": entry["endpoint"],
                "namespace_prefix": entry["namespace_prefix"],
                "allow_private_ips": body.allow_private_ips,
            },
        )
        return entry

    @router.get("/api/v1/admin/credentials/targets")
    async def admin_list_credential_targets(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin_or_auditor(principal)
        targets = rt.credential_relay.list_targets()
        if not principal.is_admin:
            targets = [
                t for t in targets if t.get("tenant_id") in (None, principal.tenant_id)
            ]
        return {"targets": targets}

    @router.post("/api/v1/admin/credentials/targets")
    async def admin_register_credential_target(
        body: CredentialTargetCreateRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        await rt.startup()
        sec.require_admin(principal)
        target = CredentialTarget(
            name=body.name.strip(),
            secret_value=body.secret_value,
            allowed_hosts=body.allowed_hosts,
            inject_header=body.inject_header,
            inject_prefix=body.inject_prefix,
            tenant_id=body.tenant_id,
            allow_private_ips=body.allow_private_ips,
            allow_http=body.allow_http,
        )
        try:
            rt.credential_relay.register_secret(target)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        summary = target.safe_summary()
        await rt.control_plane_store.upsert("credential_targets", target.name, summary)
        return {"target": summary}

    return router
