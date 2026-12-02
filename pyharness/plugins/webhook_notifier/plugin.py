from __future__ import annotations

import logging
from typing import Any

import httpx

from pyharness.api.security_deps import SecurityDeps
from pyharness.core.plugin import HarnessPlugin, PluginContext
from pyharness.plugins.webhook_notifier.router import build_webhook_router
from pyharness.plugins.webhook_notifier.service import WebhookNotifierService
from pyharness.runtime.schemas import HarnessHook, ToolCall, ToolResult
from pyharness.security import current_principal

logger = logging.getLogger(__name__)


class _WebhookEventHook(HarnessHook):
    """Lightweight hook dispatching security/error notifications to subscribed tenant webhooks."""

    def __init__(self, service: WebhookNotifierService) -> None:
        self._service = service

    async def after_tool(
        self,
        session_id: str,
        turn_id: str,
        call: ToolCall,
        result: ToolResult,
    ) -> ToolResult:
        if result.is_error and result.error_type in {"policy_denied", "approval_rejected"}:
            principal = current_principal.get()
            tenant_id = principal.tenant_id if principal else "default"
            try:
                await self._service.dispatch_event(
                    "security_alert",
                    {
                        "session_id": session_id,
                        "turn_id": turn_id,
                        "tool_name": call.name,
                        "error_type": result.error_type,
                        "detail": result.content[:300],
                    },
                    tenant_id=tenant_id,
                )
            except Exception as exc:
                logger.warning("Webhook dispatch failed cleanly: %s", exc)
        return result


class WebhookNotifierPlugin(HarnessPlugin):
    """
    Reference First-Party Enterprise Plugin built on PyHarness PluginContext v2.

    Demonstrates the canonical pattern for adding new full-stack features with ZERO edits
    to core engine or API monolith files:
    1. Declares dependencies via `requires = ("engine", "control_plane_store")`.
    2. Hydrates persistent state from `ControlPlaneStore` and registers reversible LIFO `effect()`s.
    3. Exposes its own FastAPI `APIRouter` via `get_router(ctx)` reusing `SecurityDeps`.
    4. Declares dynamic Admin Console UI metadata via `get_ui_manifest(ctx)`.
    """

    name = "webhook_notifier"
    profiles = frozenset({"enterprise", "standalone"})
    requires = ("engine", "control_plane_store")

    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient | None = None,
        resolve_dns: bool = True,
    ) -> None:
        self._http_client = http_client
        self._resolve_dns = resolve_dns
        self.service: WebhookNotifierService | None = None

    async def install(self, ctx: PluginContext) -> None:
        store = ctx.get("control_plane_store")
        engine = ctx.get("engine")

        service = WebhookNotifierService(
            store=store,
            http_client=self._http_client,
            resolve_dns=self._resolve_dns,
        )
        await service.hydrate_from_store()
        self.service = service

        dispose_hook = engine.add_hook(_WebhookEventHook(service))
        ctx.provide("webhook_notifier", service)
        ctx.effect(dispose_hook)
        ctx.effect(service.aclose)

    def get_router(self, ctx: PluginContext) -> Any | None:
        if self.service is None or not ctx.has("runtime"):
            return None
        sec = SecurityDeps(ctx.get("runtime"))
        return build_webhook_router(self.service, sec)

    def get_ui_manifest(self, ctx: PluginContext) -> dict[str, Any] | None:
        return {
            "admin_tabs": [
                {
                    "id": "webhook_notifier",
                    "title": "Webhook 通知",
                    "subtitle": "将高危审批与安全拦截告警实时推送至企业 IM / 回调地址（内置 SSRF 防护与持久化存储）",
                    "icon": "🔔",
                    "endpoint": "/api/v1/plugins/webhooks",
                    "id_field": "webhook_id",
                    "items_key": "webhooks",
                    "supports_test": True,
                    "supports_delete": True,
                    "fields": [
                        {
                            "name": "name",
                            "label": "通知通道名称",
                            "type": "text",
                            "required": True,
                            "placeholder": "例如：运维值班飞书群",
                        },
                        {
                            "name": "url",
                            "label": "回调 URL (HTTPS)",
                            "type": "url",
                            "required": True,
                            "placeholder": "https://hooks.example.com/pyharness",
                        },
                        {
                            "name": "events",
                            "label": "订阅事件 (逗号分隔)",
                            "type": "list",
                            "default": "approval_required,security_alert",
                        },
                        {
                            "name": "secret",
                            "label": "HMAC 签名密钥 (可选)",
                            "type": "password",
                            "placeholder": "留空则不附加签名头",
                        },
                    ],
                }
            ]
        }
