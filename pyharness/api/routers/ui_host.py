from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse


def _guess_media_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".webmanifest":
        return "application/manifest+json"
    if suffix in {".js", ".mjs"}:
        return "application/javascript; charset=utf-8"
    if suffix == ".css":
        return "text/css; charset=utf-8"
    if suffix == ".html":
        return "text/html; charset=utf-8"
    if suffix == ".svg":
        return "image/svg+xml"
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


def build_ui_host_router(ui_dir: Path, web_dist_dir: Path) -> APIRouter:
    router = APIRouter(include_in_schema=False)

    @router.get("/")
    async def serve_root_ui():
        dist_index = web_dist_dir / "index.html"
        if dist_index.is_file():
            return FileResponse(dist_index, media_type="text/html; charset=utf-8")
        embedded_index = ui_dir / "index.html"
        if embedded_index.is_file():
            return FileResponse(
                embedded_index,
                media_type="text/html; charset=utf-8",
                headers={"Cache-Control": "no-cache"},
            )
        return HTMLResponse(
            "<h1>PyHarness Enterprise API v0.6.0</h1><p>Visit <a href='/docs'>/docs</a>.</p>"
        )

    @router.get("/manifest.webmanifest")
    async def serve_manifest():
        for candidate in (web_dist_dir / "manifest.webmanifest", ui_dir / "manifest.webmanifest"):
            if candidate.is_file():
                return FileResponse(candidate, media_type="application/manifest+json")
        raise HTTPException(status_code=404, detail="Manifest not found.")

    @router.get("/ui")
    @router.get("/ui/")
    async def serve_embedded_ui_index():
        embedded_index = ui_dir / "index.html"
        if not embedded_index.is_file():
            raise HTTPException(status_code=404, detail="Embedded UI not found.")
        return FileResponse(
            embedded_index,
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "no-cache"},
        )

    @router.get("/ui/{asset_path:path}")
    async def serve_embedded_ui_asset(asset_path: str):
        if not asset_path or ".." in asset_path.split("/"):
            raise HTTPException(status_code=400, detail="Invalid asset path.")
        candidate = (ui_dir / asset_path).resolve()
        if not candidate.is_relative_to(ui_dir) or not candidate.is_file():
            raise HTTPException(status_code=404, detail="UI asset not found.")
        return FileResponse(
            candidate,
            media_type=_guess_media_type(candidate),
            headers={"Cache-Control": "no-cache"},
        )

    @router.get("/assets/{asset_path:path}")
    async def serve_vite_dist_asset(asset_path: str):
        assets_root = (web_dist_dir / "assets").resolve()
        if not assets_root.is_dir() or ".." in asset_path.split("/"):
            raise HTTPException(status_code=404, detail="Asset not found.")
        candidate = (assets_root / asset_path).resolve()
        if not candidate.is_relative_to(assets_root) or not candidate.is_file():
            raise HTTPException(status_code=404, detail="Asset not found.")
        return FileResponse(candidate, media_type=_guess_media_type(candidate))

    return router
