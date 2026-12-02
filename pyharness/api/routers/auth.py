from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from pyharness.api.security_deps import SecurityDeps
from pyharness.runtime import ModelRouterLLMClient
from pyharness.security import AuthenticationError, Principal

if TYPE_CHECKING:
    from pyharness.api.deps import RuntimeContainer

APP_VERSION = "0.6.0"


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


def build_auth_router(
    rt: RuntimeContainer,
    sec: SecurityDeps,
    *,
    ui_dir: Path,
    web_dist_dir: Path,
) -> APIRouter:
    router = APIRouter(tags=["health-and-auth"])

    @router.get("/health")
    async def health() -> dict[str, Any]:
        verbose = os.getenv("HARNESS_HEALTH_VERBOSE", "").strip().lower() in {"true", "1", "yes"}
        if rt.auth_manager.mode == "enforce" and not verbose:
            return {
                "status": "ok",
                "version": APP_VERSION,
                "auth_mode": rt.auth_manager.mode,
            }

        readiness = [asdict(r) for r in rt.skill_router.check_readiness(rt.tools)]
        resp: dict[str, Any] = {
            "status": "ok",
            "version": APP_VERSION,
            "profile": rt.profile,
            "auth_mode": rt.auth_manager.mode,
            "enforce_four_eyes": rt.approval_broker.enforce_four_eyes,
            "ui_available": (ui_dir / "index.html").is_file() or (web_dist_dir / "index.html").is_file(),
            "mounted_plugins": rt.plugin_context.mounted_plugins(),
            "journal_backend": rt.journal.backend_name,
            "artifact_store": rt.artifact_store.store_name,
            "sandbox_provider": rt.python_sandbox.provider.provider_name,
            "coordination_backend": rt.coordination.backend_name,
            "vector_store": rt.rag.dense.store_name,
            "policy_rules_loaded": len(rt.policy_engine.rules),
            "subagent_profiles": [p.name for p in rt.subagent_manager.list_profiles()],
            "tools_loaded": [t.name for t in rt.tools.list_specs()],
            "skills_loaded": [s.name for s in rt.skill_router.list_skills()],
            "skill_readiness": readiness,
            "admission_stats": rt.admission_controller.stats(),
            "scheduled_tasks_count": len(rt.scheduler.list_tasks()),
            "credential_targets_count": len(rt.credential_relay.list_targets()),
        }
        if isinstance(rt.llm, ModelRouterLLMClient):
            resp["model_routes"] = rt.llm.route_health()
        return resp

    @router.get("/metrics", response_class=PlainTextResponse)
    async def prometheus_metrics(request: Request) -> PlainTextResponse:
        if os.getenv("HARNESS_METRICS_AUTH", "").strip().lower() in {"true", "1", "yes"}:
            principal = await sec.require_principal(request)
            sec.require_admin_or_auditor(principal)
        return PlainTextResponse(
            content=rt.telemetry.render_prometheus(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    @router.post("/api/v1/auth/login")
    async def auth_login(body: LoginRequest) -> dict[str, Any]:
        """Authenticate username/password against registered accounts and issue an HS256 JWT with JTI."""
        try:
            principal = rt.auth_manager.authenticate_password(body.username, body.password)
        except AuthenticationError as exc:
            status = 429 if "too many" in str(exc).lower() else 401
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        token = rt.auth_manager.issue_token(principal, expires_in_seconds=86400)
        return {
            "access_token": token,
            "token_type": "bearer",
            "principal": principal.to_dict(),
        }

    @router.post("/api/v1/auth/logout")
    async def auth_logout(
        request: Request,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        """Revoke the caller's current JWT `jti` across all workers."""
        auth_hdr = (request.headers.get("authorization") or "").strip()
        revoked_jti: str | None = None
        if auth_hdr.lower().startswith("bearer "):
            raw_token = auth_hdr[7:].strip()
            if raw_token:
                revoked_jti = await rt.auth_manager.arevoke_token(raw_token)
        return {
            "logged_out": True,
            "revoked": bool(revoked_jti),
            "revoked_jti": revoked_jti,
            "user_id": principal.user_id,
        }

    @router.get("/api/v1/auth/me")
    async def auth_me(principal: Principal = Depends(sec.require_principal)) -> dict[str, Any]:
        return {
            "auth_mode": rt.auth_manager.mode,
            "enforce_four_eyes": rt.approval_broker.enforce_four_eyes,
            "principal": principal.to_dict(),
        }

    @router.get("/api/v1/auth/demo-accounts")
    async def auth_demo_accounts() -> dict[str, Any]:
        accounts = rt.auth_manager.list_demo_accounts()
        return {
            "enabled": bool(accounts),
            "auth_mode": rt.auth_manager.mode,
            "accounts": accounts,
        }

    @router.get("/api/v1/ui/manifest")
    async def ui_manifest(request: Request) -> dict[str, Any]:
        """Expose dynamic UI extension metadata declared by mounted `HarnessPlugin`s."""
        await rt.startup()
        if rt.auth_manager.mode == "enforce":
            await sec.require_principal(request)
        return {
            "version": APP_VERSION,
            "profile": rt.profile,
            "mounted_plugins": rt.plugin_context.mounted_plugins(),
            "plugins": rt.plugin_context.collect_ui_manifests(),
        }

    return router
