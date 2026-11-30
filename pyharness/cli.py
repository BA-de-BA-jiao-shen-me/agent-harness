from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Sequence

import httpx


def _find_chromium_app_binary() -> str | None:
    """
    Locate a Chromium-based desktop browser binary supporting `--app=<url>` frameless
    window mode across Windows, macOS, and Linux.
    """
    if sys.platform == "win32":
        for name in ("msedge.exe", "msedge", "chrome.exe", "chrome", "brave.exe", "chromium.exe"):
            found = shutil.which(name)
            if found:
                return found

        program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        program_files_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        local_app_data = os.environ.get("LOCALAPPDATA", "")

        candidates = [
            Path(program_files_x86) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(program_files) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(program_files) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(program_files_x86) / "Google" / "Chrome" / "Application" / "chrome.exe",
        ]
        if local_app_data:
            candidates.extend(
                [
                    Path(local_app_data) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                    Path(local_app_data) / "Google" / "Chrome" / "Application" / "chrome.exe",
                ]
            )
        for path in candidates:
            if path.is_file():
                return str(path)
        return None

    if sys.platform == "darwin":
        mac_candidates = [
            Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
            Path("/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"),
        ]
        for path in mac_candidates:
            if path.is_file():
                return str(path)
        for name in ("microsoft-edge", "google-chrome", "chromium"):
            found = shutil.which(name)
            if found:
                return found
        return None

    for name in (
        "microsoft-edge",
        "microsoft-edge-stable",
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
        "brave-browser",
    ):
        found = shutil.which(name)
        if found:
            return found
    return None


def _launch_ui_window(url: str, *, app_mode: bool = False) -> str:
    """
    Launch the PyHarness Web/Desktop UI.

    When `app_mode=True`, attempts to open a native frameless desktop app window using
    Edge/Chrome `--app=<url>`, gracefully falling back to `webbrowser.open(url)` if no
    compatible Chromium/Edge binary is installed.

    Returns `"app_window"` or `"browser"`.
    """
    if app_mode:
        binary = _find_chromium_app_binary()
        if binary:
            try:
                subprocess.Popen(
                    [binary, f"--app={url}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return "app_window"
            except OSError:
                pass
    webbrowser.open(url)
    return "browser"


def _build_browser_url(host: str, port: int) -> str:
    client_host = "127.0.0.1" if host in {"0.0.0.0", "::", ""} else host
    return f"http://{client_host}:{port}/"


def _format_health_summary(data: dict[str, Any], base_url: str) -> str:
    status = data.get("status", "unknown")
    version = data.get("version", "unknown")
    profile = data.get("profile", "unknown")
    auth_mode = data.get("auth_mode", "unknown")
    artifact_store = data.get("artifact_store", "unknown")
    sandbox_provider = data.get("sandbox_provider")
    journal_backend = data.get("journal_backend")

    plugins = data.get("mounted_plugins") or []
    plugins_str = ", ".join(str(p) for p in plugins) if plugins else "none"

    tools = data.get("tools_loaded") or []
    tools_count = len(tools) if isinstance(tools, list) else int(tools or 0)

    lines: list[str] = [
        f"PyHarness Enterprise Control Plane ({base_url})",
        f"  Status          : {status}",
        f"  Version         : {version}",
        f"  Profile         : {profile}",
        f"  Auth Mode       : {auth_mode}",
        f"  Artifact Store  : {artifact_store}",
    ]
    if journal_backend:
        lines.append(f"  Journal Backend : {journal_backend}")
    if sandbox_provider:
        lines.append(f"  Sandbox         : {sandbox_provider}")
    lines.append(f"  Mounted Plugins : {len(plugins)} ({plugins_str})")
    lines.append(f"  Tools Loaded    : {tools_count}")

    # Skills readiness summary
    readiness = data.get("skill_readiness")
    skills_loaded = data.get("skills_loaded") or []
    if isinstance(readiness, list):
        ready_count = sum(1 for item in readiness if isinstance(item, dict) and item.get("ready"))
        lines.append(f"  Skills Readiness: {ready_count}/{len(readiness)} ready")
        for item in readiness:
            if not isinstance(item, dict):
                continue
            name = item.get("skill_name") or item.get("name") or "unknown"
            state = "ready" if item.get("ready") else "not-ready"
            missing = item.get("missing_tools") or []
            suffix = f" (missing: {', '.join(missing)})" if missing else ""
            lines.append(f"    - {name}: {state}{suffix}")
    else:
        lines.append(f"  Skills Loaded   : {len(skills_loaded)}")

    # Model routes summary
    routes = data.get("model_routes")
    if isinstance(routes, list) and routes:
        lines.append(f"  Model Routes    : {len(routes)} configured")
        for route in routes:
            if not isinstance(route, dict):
                continue
            r_name = route.get("name", "unnamed")
            r_tier = route.get("tier", "default")
            r_state = route.get("state", "closed")
            r_weight = route.get("weight", 1)
            r_ok = route.get("total_successes", 0)
            r_err = route.get("total_failures", 0)
            lines.append(
                f"    - {r_name} [tier={r_tier}, weight={r_weight}, breaker={r_state}, ok={r_ok}, err={r_err}]"
            )
    elif isinstance(routes, dict) and routes:
        lines.append(f"  Model Routes    : {json.dumps(routes, ensure_ascii=False)}")
    else:
        lines.append("  Model Routes    : default (single provider)")

    return "\n".join(lines)


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    ui_url = _build_browser_url(args.host, args.port)
    timer: threading.Timer | None = None

    if args.app or args.open:
        app_mode = bool(args.app)

        def _open_delayed() -> None:
            mode = _launch_ui_window(ui_url, app_mode=app_mode)
            label = "native app window" if mode == "app_window" else "default browser"
            print(f"[pyharness] Launched {label} -> {ui_url}", flush=True)

        timer = threading.Timer(1.2, _open_delayed)
        timer.daemon = True
        timer.start()

    print(
        f"[pyharness] Starting PyHarness Enterprise server on http://{args.host}:{args.port}/",
        flush=True,
    )
    try:
        uvicorn.run(
            "pyharness.api.main:app",
            host=args.host,
            port=args.port,
            reload=args.reload,
        )
    finally:
        if timer is not None:
            timer.cancel()
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    base_url = args.url.rstrip("/")
    health_url = f"{base_url}/health"
    try:
        resp = httpx.get(health_url, timeout=args.timeout)
    except httpx.HTTPError as exc:
        print(
            f"Error: Unable to reach PyHarness server at {health_url} ({exc}).\n"
            f"Hint: Start the server with 'pyharness serve' or 'python -m pyharness.cli serve'.",
            file=sys.stderr,
        )
        return 1

    if resp.status_code != 200:
        print(
            f"Error: Health check at {health_url} returned HTTP {resp.status_code}: {resp.text[:240]}",
            file=sys.stderr,
        )
        return 1

    try:
        data = resp.json()
    except ValueError as exc:
        print(
            f"Error: Invalid JSON response from {health_url}: {exc}",
            file=sys.stderr,
        )
        return 1

    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(_format_health_summary(data, base_url))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pyharness",
        description="PyHarness Enterprise Agent Runtime CLI Launcher & Diagnostics",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser(
        "serve",
        help="Start the PyHarness Enterprise API & Workbench server",
    )
    serve_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host address (default: 127.0.0.1)",
    )
    serve_parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Bind TCP port (default: 8000)",
    )
    serve_parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable Uvicorn auto-reload for local development",
    )
    serve_parser.add_argument(
        "--open",
        action="store_true",
        help="Open the Workbench UI in the default browser after startup",
    )
    serve_parser.add_argument(
        "--app",
        action="store_true",
        help="Launch a frameless native desktop app window via Edge/Chrome --app mode (falls back to browser)",
    )
    serve_parser.set_defaults(func=_cmd_serve)

    status_parser = subparsers.add_parser(
        "status",
        help="Inspect live PyHarness server health, plugins, tools, skills readiness, and model routes",
    )
    status_parser.add_argument(
        "--url",
        default="http://127.0.0.1:8000",
        help="Base URL of the PyHarness server (default: http://127.0.0.1:8000)",
    )
    status_parser.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="HTTP request timeout in seconds (default: 5.0)",
    )
    status_parser.add_argument(
        "--json",
        action="store_true",
        help="Print raw /health JSON payload",
    )
    status_parser.set_defaults(func=_cmd_status)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
