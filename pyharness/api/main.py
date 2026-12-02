from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from pyharness.api.deps import DEFAULT_SYSTEM_PROMPT, RuntimeContainer
from pyharness.api.routers import (
    build_admin_router,
    build_auth_router,
    build_chat_router,
    build_knowledge_router,
    build_sessions_router,
    build_ui_host_router,
)
from pyharness.api.routers.auth import APP_VERSION
from pyharness.api.security_deps import SecurityDeps


def _parse_cors_origins(auth_mode: str) -> list[str]:
    raw = os.getenv("HARNESS_CORS_ORIGINS", "").strip()
    if raw:
        return [o.strip() for o in raw.split(",") if o.strip()]
    if auth_mode == "enforce":
        return ["http://localhost:3000", "http://127.0.0.1:3000"]
    return ["*"]


def create_app(container: RuntimeContainer | None = None) -> FastAPI:
    """
    Thin modular FastAPI application factory for PyHarness v0.6.0.

    Mounts:
    - 6 core domain routers (`ui_host`, `auth`, `sessions`, `chat`, `knowledge`, `admin`)
    - Dynamic `APIRouter`s declared by mounted `HarnessPlugin`s via `PluginContext.collect_routers()`
    """
    rt = container or RuntimeContainer()
    ui_dir = (Path(__file__).resolve().parent.parent / "ui").resolve()
    web_dist_dir = (Path(__file__).resolve().parent.parent.parent / "web" / "dist").resolve()
    sec = SecurityDeps(rt)
    mounted_router_ids: set[int] = set()

    def _mount_plugin_routers(target_app: FastAPI) -> None:
        for plugin_router in rt.plugin_context.collect_routers():
            rid = id(plugin_router)
            if rid in mounted_router_ids:
                continue
            target_app.include_router(plugin_router)
            mounted_router_ids.add(rid)

    @asynccontextmanager
    async def lifespan(current_app: FastAPI):
        await rt.startup()
        _mount_plugin_routers(current_app)
        try:
            yield
        finally:
            await rt.ashutdown()

    app = FastAPI(
        title="PyHarness Enterprise Agent API",
        version=APP_VERSION,
        description=(
            "Enterprise DSH-Grade Agent Harness Platform (v0.6.0) with Modular Plugin Microkernel v2, "
            "Persistent ControlPlaneStore, Multi-Pod Coordination, Hardened AST/SQL/SSRF/OOM Security, "
            "Embedded Dual-Workbench Web Software (Zero-Node + Vue 3 SPA), Account/JWT + JTI Revocation, "
            "Multi-Session & Project CRUD, Multi-Format Document Parser, Hot Admin Control Plane, "
            "KV-Cache-Optimal Context Engine, Tool Output Offloading, Steer/Follow-up, Interactive "
            "Clarification, In-Place Session Tree, Four-Eyes SoD Approvals, and SHA-256 Audit Hash Chain."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_parse_cors_origins(rt.auth_manager.mode),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.runtime = rt
    app.state.security_deps = sec

    # Core modular domain routers
    app.include_router(build_ui_host_router(ui_dir, web_dist_dir))
    app.include_router(build_auth_router(rt, sec, ui_dir=ui_dir, web_dist_dir=web_dist_dir))
    app.include_router(
        build_sessions_router(rt, sec, default_system_prompt=DEFAULT_SYSTEM_PROMPT)
    )
    app.include_router(build_chat_router(rt, sec, default_system_prompt=DEFAULT_SYSTEM_PROMPT))
    app.include_router(build_knowledge_router(rt, sec))
    app.include_router(build_admin_router(rt, sec))

    # Mount routers for plugins already installed prior to create_app() (e.g. unit/integration tests)
    _mount_plugin_routers(app)

    return app


app = create_app()
