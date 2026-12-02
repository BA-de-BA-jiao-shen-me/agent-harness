from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
import uuid
from typing import Any

import httpx
from pydantic import BaseModel, Field

from pyharness.core.control_plane_store import ControlPlaneStore
from pyharness.security.credential_relay import validate_outbound_url

logger = logging.getLogger(__name__)

WEBHOOK_NAMESPACE = "plugin:webhook_notifier"
SUPPORTED_WEBHOOK_EVENTS = frozenset(
    {
        "approval_required",
        "security_alert",
        "scheduled_task_run",
        "turn_complete",
        "error",
        "test",
    }
)


class WebhookSubscription(BaseModel):
    webhook_id: str = Field(default_factory=lambda: f"wh_{uuid.uuid4().hex[:10]}")
    name: str = Field(..., min_length=1, max_length=120)
    url: str = Field(..., min_length=1, max_length=2048)
    events: list[str] = Field(default_factory=lambda: ["approval_required", "security_alert"])
    tenant_id: str = "default"
    secret: str | None = None
    enabled: bool = True
    allow_private_ips: bool = False
    created_at_ms: int = Field(default_factory=lambda: int(time.time() * 1000))

    def safe_dict(self) -> dict[str, Any]:
        return {
            "webhook_id": self.webhook_id,
            "name": self.name,
            "url": self.url,
            "events": list(self.events),
            "tenant_id": self.tenant_id,
            "has_secret": bool(self.secret),
            "enabled": self.enabled,
            "allow_private_ips": self.allow_private_ips,
            "created_at_ms": self.created_at_ms,
        }


class WebhookDeliveryResult(BaseModel):
    webhook_id: str
    event_type: str
    ok: bool
    status_code: int | None = None
    error: str | None = None
    delivered_at_ms: int = Field(default_factory=lambda: int(time.time() * 1000))


class WebhookNotifierService:
    """
    Reference Enterprise Plugin Service demonstrating:
    - Persistent configuration via `ControlPlaneStore` (`plugin:webhook_notifier` namespace)
    - Anti-SSRF URL validation reusing `validate_outbound_url` (with DNS pinning guard)
    - Optional HMAC-SHA256 request signing (`X-PyHarness-Signature`)
    - Strict multi-tenant scoping & bounded in-memory delivery history
    """

    def __init__(
        self,
        store: ControlPlaneStore,
        *,
        http_client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 10.0,
        resolve_dns: bool = True,
    ) -> None:
        self._store = store
        self._client = http_client or httpx.AsyncClient(
            timeout=timeout_seconds,
            follow_redirects=False,
        )
        self._owns_client = http_client is None
        self._timeout_seconds = timeout_seconds
        self._resolve_dns = resolve_dns
        self._subscriptions: dict[str, WebhookSubscription] = {}
        self._recent_deliveries: list[WebhookDeliveryResult] = []

    async def hydrate_from_store(self) -> int:
        raw_items = await self._store.list_namespace(WEBHOOK_NAMESPACE)
        loaded = 0
        for key, payload in raw_items.items():
            try:
                sub = WebhookSubscription.model_validate(payload)
                self._subscriptions[sub.webhook_id] = sub
                loaded += 1
            except Exception as exc:
                logger.warning("Skipping invalid persisted webhook '%s': %s", key, exc)
        return loaded

    def _validate_url(self, url: str, *, allow_private_ips: bool) -> None:
        validate_outbound_url(
            url,
            allow_http=allow_private_ips,
            allow_private_ips=allow_private_ips,
            resolve_dns=self._resolve_dns if self._owns_client else False,
        )

    async def create_subscription(
        self,
        *,
        name: str,
        url: str,
        events: list[str] | str | None = None,
        tenant_id: str = "default",
        secret: str | None = None,
        enabled: bool = True,
        allow_private_ips: bool = False,
    ) -> WebhookSubscription:
        clean_url = url.strip()
        self._validate_url(clean_url, allow_private_ips=allow_private_ips)

        if isinstance(events, str):
            norm_events = [e.strip() for e in events.split(",") if e.strip()]
        elif isinstance(events, list):
            norm_events = [str(e).strip() for e in events if str(e).strip()]
        else:
            norm_events = ["approval_required", "security_alert"]
        if not norm_events:
            norm_events = ["approval_required", "security_alert"]

        sub = WebhookSubscription(
            name=name.strip(),
            url=clean_url,
            events=norm_events,
            tenant_id=tenant_id,
            secret=(secret.strip() or None) if isinstance(secret, str) else None,
            enabled=bool(enabled),
            allow_private_ips=bool(allow_private_ips),
        )
        await self._store.upsert(WEBHOOK_NAMESPACE, sub.webhook_id, sub.model_dump(mode="json"))
        self._subscriptions[sub.webhook_id] = sub
        return sub

    def list_subscriptions(
        self,
        *,
        tenant_id: str | None = None,
        is_admin: bool = False,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for sub in sorted(
            self._subscriptions.values(),
            key=lambda s: s.created_at_ms,
            reverse=True,
        ):
            if not is_admin and tenant_id is not None and sub.tenant_id != tenant_id:
                continue
            out.append(sub.safe_dict())
        return out

    def list_recent_deliveries(self, limit: int = 20) -> list[dict[str, Any]]:
        return [d.model_dump() for d in self._recent_deliveries[-max(1, limit) :]]

    async def delete_subscription(
        self,
        webhook_id: str,
        *,
        tenant_id: str,
        is_admin: bool = False,
    ) -> bool:
        sub = self._subscriptions.get(webhook_id)
        if sub is None:
            return False
        if not is_admin and sub.tenant_id != tenant_id:
            raise PermissionError(f"Cross-tenant deletion denied for webhook '{webhook_id}'.")
        self._subscriptions.pop(webhook_id, None)
        await self._store.delete(WEBHOOK_NAMESPACE, webhook_id)
        return True

    async def _deliver_one(
        self,
        sub: WebhookSubscription,
        event_type: str,
        payload: dict[str, Any],
    ) -> WebhookDeliveryResult:
        try:
            self._validate_url(sub.url, allow_private_ips=sub.allow_private_ips)
            body_bytes = json.dumps(
                {
                    "event_type": event_type,
                    "tenant_id": sub.tenant_id,
                    "timestamp_ms": int(time.time() * 1000),
                    "payload": payload,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
            headers = {
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "PyHarness-WebhookNotifier/0.6.0",
                "X-PyHarness-Event": event_type,
            }
            if sub.secret:
                sig = hmac.new(sub.secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
                headers["X-PyHarness-Signature"] = f"sha256={sig}"

            resp = await self._client.post(
                sub.url,
                content=body_bytes,
                headers=headers,
                timeout=self._timeout_seconds,
                follow_redirects=False,
            )
            ok = 200 <= resp.status_code < 300
            result = WebhookDeliveryResult(
                webhook_id=sub.webhook_id,
                event_type=event_type,
                ok=ok,
                status_code=resp.status_code,
                error=None if ok else f"HTTP {resp.status_code}",
            )
        except Exception as exc:
            result = WebhookDeliveryResult(
                webhook_id=sub.webhook_id,
                event_type=event_type,
                ok=False,
                error=str(exc),
            )
        self._recent_deliveries.append(result)
        if len(self._recent_deliveries) > 100:
            self._recent_deliveries = self._recent_deliveries[-100:]
        return result

    async def dispatch_event(
        self,
        event_type: str,
        payload: dict[str, Any],
        *,
        tenant_id: str = "default",
    ) -> list[WebhookDeliveryResult]:
        targets = [
            sub
            for sub in self._subscriptions.values()
            if sub.enabled
            and (sub.tenant_id == tenant_id or sub.tenant_id == "*")
            and (event_type in sub.events or "*" in sub.events)
        ]
        results: list[WebhookDeliveryResult] = []
        for sub in targets:
            results.append(await self._deliver_one(sub, event_type, payload))
        return results

    async def test_subscription(
        self,
        webhook_id: str,
        *,
        tenant_id: str,
        is_admin: bool = False,
    ) -> WebhookDeliveryResult:
        sub = self._subscriptions.get(webhook_id)
        if sub is None:
            raise KeyError(f"Webhook '{webhook_id}' not found.")
        if not is_admin and sub.tenant_id != tenant_id:
            raise PermissionError(f"Cross-tenant test denied for webhook '{webhook_id}'.")
        return await self._deliver_one(
            sub,
            "test",
            {"message": f"PyHarness v0.6.0 connectivity test for '{sub.name}'."},
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
