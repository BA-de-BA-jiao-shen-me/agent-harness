from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from pyharness.api.security_deps import SecurityDeps
from pyharness.plugins.webhook_notifier.service import WebhookNotifierService
from pyharness.security import Principal


class WebhookCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    url: str = Field(..., min_length=1, max_length=2048)
    events: list[str] | str = Field(default_factory=lambda: ["approval_required", "security_alert"])
    secret: str | None = None
    enabled: bool = True
    allow_private_ips: bool = False


def build_webhook_router(
    service: WebhookNotifierService,
    sec: SecurityDeps,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/plugins/webhooks", tags=["plugin:webhook_notifier"])

    @router.get("")
    async def list_webhooks(
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        sec.require_admin_or_auditor(principal)
        return {
            "webhooks": service.list_subscriptions(
                tenant_id=principal.tenant_id,
                is_admin=principal.is_admin,
            ),
            "recent_deliveries": service.list_recent_deliveries(limit=20),
        }

    @router.post("")
    async def create_webhook(
        body: WebhookCreateRequest,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        sec.require_admin(principal)
        try:
            sub = await service.create_subscription(
                name=body.name,
                url=body.url,
                events=body.events,
                tenant_id=principal.tenant_id,
                secret=body.secret,
                enabled=body.enabled,
                allow_private_ips=body.allow_private_ips,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"webhook": sub.safe_dict()}

    @router.delete("/{webhook_id}")
    async def delete_webhook(
        webhook_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        sec.require_admin(principal)
        try:
            deleted = await service.delete_subscription(
                webhook_id,
                tenant_id=principal.tenant_id,
                is_admin=principal.is_admin,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Webhook '{webhook_id}' not found.")
        return {"webhook_id": webhook_id, "deleted": True}

    @router.post("/{webhook_id}/test")
    async def test_webhook(
        webhook_id: str,
        principal: Principal = Depends(sec.require_principal),
    ) -> dict[str, Any]:
        sec.require_admin(principal)
        try:
            res = await service.test_subscription(
                webhook_id,
                tenant_id=principal.tenant_id,
                is_admin=principal.is_admin,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return res.model_dump()

    return router
