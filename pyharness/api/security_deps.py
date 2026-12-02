from __future__ import annotations

import base64
import binascii
import json
from email.parser import BytesParser
from email.policy import default as email_default_policy
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException, Request

from pyharness.security import AuthenticationError, Principal

if TYPE_CHECKING:
    from pyharness.api.deps import RuntimeContainer

MAX_UPLOAD_BYTES = 16 * 1024 * 1024  # 16 MiB streaming upload cap


async def extract_uploaded_file(
    request: Request,
    *,
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> tuple[str, bytes, dict[str, Any]]:
    """
    Stream-bounded document extractor supporting both:
    1. `application/json`: `{filename, content_base64 | content_text, ...}`
    2. `multipart/form-data`: parsed via stdlib `email.parser.BytesParser` (zero external deps).

    Enforces `max_bytes` BEFORE buffering unbounded bodies into host RAM (prevents OOM DoS).
    """
    content_type = (request.headers.get("content-type") or "").strip()
    ct_lower = content_type.lower()

    raw_cl = (request.headers.get("content-length") or "").strip()
    if raw_cl.isdigit() and int(raw_cl) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded file exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
        )

    chunks = bytearray()
    async for chunk in request.stream():
        if not chunk:
            continue
        if len(chunks) + len(chunk) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
            )
        chunks.extend(chunk)
    raw_body = bytes(chunks)

    if "application/json" in ct_lower:
        try:
            body = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="JSON body must be an object.")
        filename = str(body.get("filename") or body.get("source") or "").strip()
        if not filename:
            raise HTTPException(status_code=400, detail="Missing 'filename' field.")

        if body.get("content_base64") is not None:
            raw_b64 = str(body["content_base64"]).strip()
            if "," in raw_b64 and raw_b64.startswith("data:"):
                raw_b64 = raw_b64.split(",", 1)[1]
            try:
                file_bytes = base64.b64decode(raw_b64)
            except (ValueError, binascii.Error) as exc:
                raise HTTPException(status_code=400, detail=f"Invalid base64 content: {exc}") from exc
            if len(file_bytes) > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Decoded file exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
                )
        elif body.get("content_text") is not None:
            file_bytes = str(body["content_text"]).encode("utf-8")
            if len(file_bytes) > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Text file exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
                )
        else:
            raise HTTPException(
                status_code=400,
                detail="Provide either 'content_base64' or 'content_text'.",
            )
        extra = {
            k: v
            for k, v in body.items()
            if k not in {"filename", "source", "content_base64", "content_text"}
        }
        return filename, file_bytes, extra

    if "multipart/form-data" in ct_lower:
        if "\r" in content_type or "\n" in content_type:
            raise HTTPException(status_code=400, detail="Invalid Content-Type header.")
        mime_payload = (
            f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
            + raw_body
        )
        msg = BytesParser(policy=email_default_policy).parsebytes(mime_payload)
        if not msg.is_multipart():
            raise HTTPException(status_code=400, detail="Malformed multipart/form-data request.")

        filename = ""
        file_bytes_opt: bytes | None = None
        extra_fields: dict[str, Any] = {}
        for part in msg.iter_parts():
            disp = part.get("Content-Disposition") or ""
            field_name = part.get_param("name", header="Content-Disposition")
            part_filename = part.get_filename()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            if part_filename:
                filename = str(part_filename).strip()
                file_bytes_opt = payload
            elif field_name:
                extra_fields[str(field_name)] = payload.decode("utf-8", errors="replace").strip()
            elif "filename=" in disp and file_bytes_opt is None:
                file_bytes_opt = payload

        if not filename or file_bytes_opt is None:
            raise HTTPException(status_code=400, detail="Multipart request missing uploaded file part.")
        return filename, file_bytes_opt, extra_fields

    raise HTTPException(
        status_code=415,
        detail="Unsupported Content-Type; use 'multipart/form-data' or 'application/json'.",
    )


class SecurityDeps:
    """
    Shared FastAPI security, RBAC, and session-ownership dependencies reusable
    across all core API routers and external `HarnessPlugin` routers.
    """

    def __init__(self, runtime: RuntimeContainer) -> None:
        self.rt = runtime

    async def require_principal(self, request: Request) -> Principal:
        try:
            return await self.rt.auth_manager.aauthenticate(request.headers)
        except AuthenticationError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @staticmethod
    def require_admin(principal: Principal) -> None:
        if not principal.is_admin:
            raise HTTPException(
                status_code=403,
                detail="Admin role is required for this control-plane operation.",
            )

    @staticmethod
    def require_admin_or_auditor(principal: Principal) -> None:
        if not principal.has_any_role({"admin", "auditor"}):
            raise HTTPException(
                status_code=403,
                detail="Admin or auditor role is required to view this control-plane resource.",
            )

    async def assert_session_access(
        self,
        session_id: str,
        principal: Principal,
        *,
        allow_missing: bool = True,
        claim_if_missing: bool = False,
    ) -> None:
        """
        Verify tenant & owner access to `session_id`.
        - If `claim_if_missing=True` and the session does not yet exist, atomically binds
          ownership to `principal` so another tenant cannot pre-poison or hijack it.
        - If `allow_missing=False` and the session does not exist, raises HTTP 404.
        """
        record = await self.rt.journal.get_session(session_id)
        if record is None:
            if claim_if_missing:
                await self.rt.journal.ensure_session(
                    session_id,
                    tenant_id=principal.tenant_id,
                    owner_user_id=principal.user_id,
                )
                return
            if not allow_missing:
                raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
            return

        if principal.is_admin:
            return
        if record.tenant_id != principal.tenant_id:
            raise HTTPException(
                status_code=403,
                detail=f"Cross-tenant access denied for session '{session_id}'.",
            )
        if (
            record.owner_user_id not in (principal.user_id, "anonymous")
            and not principal.has_any_role({"auditor", "approver", "admin"})
        ):
            raise HTTPException(
                status_code=403,
                detail=f"Access denied: session '{session_id}' belongs to another user.",
            )
