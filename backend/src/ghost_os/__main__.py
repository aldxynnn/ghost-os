"""CLI / sidecar entry point (`python -m ghost_os` or packaged `ghost-os-backend.exe`).

Enforces strict 127.0.0.1 loopback binding, supports graceful shutdown requested by the
Electron main process, and exits automatically when its parent process disappears.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
from collections.abc import Callable

import uvicorn

from ghost_os import __version__
from ghost_os.config import GhostSettings, validate_loopback_host
from ghost_os.logging_utils import configure_logging, register_runtime_secret

logger = logging.getLogger("ghost_os")


def run_self_check() -> int:
    """Verify that all runtime dependencies (incl. frozen PyInstaller bundles) import cleanly."""
    report: dict[str, object] = {
        "version": __version__,
        "frozen": bool(getattr(sys, "frozen", False)),
    }
    modules = [
        "fastapi",
        "uvicorn",
        "pydantic",
        "httpx",
        "PIL",
        "mss",
        "websockets",
        "ghost_os.api.server",
        "ghost_os.bridge",
        "ghost_os.mesh",
        "ghost_os.skills",
        "ghost_os.history",
    ]
    if sys.platform == "win32":
        modules.append("uiautomation")
    failures: dict[str, str] = {}
    for name in modules:
        try:
            __import__(name)
        except Exception as exc:  # pragma: no cover - exercised in packaged builds
            failures[name] = f"{type(exc).__name__}: {exc}"
    report["checked"] = modules
    report["failures"] = failures
    report["ok"] = not failures
    print(json.dumps(report, indent=2))
    return 0 if not failures else 1


def start_parent_watchdog(parent_pid: int, on_parent_exit: Callable[[], None]) -> threading.Thread:
    """Invoke `on_parent_exit` as soon as the parent (Electron) process terminates."""

    def _watch() -> None:
        if sys.platform == "win32":
            import ctypes

            synchronize = 0x00100000
            infinite = 0xFFFFFFFF
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(synchronize, False, parent_pid)
            if not handle:
                logger.warning("Parent PID %s not found; shutting down sidecar.", parent_pid)
                on_parent_exit()
                return
            try:
                kernel32.WaitForSingleObject(handle, infinite)
            finally:
                kernel32.CloseHandle(handle)
        else:  # pragma: no cover - non-Windows fallback
            import os
            import time

            while True:
                try:
                    os.kill(parent_pid, 0)
                except OSError:
                    break
                time.sleep(1.0)
        logger.warning("Parent process %s exited; stopping GhostOS backend.", parent_pid)
        on_parent_exit()

    thread = threading.Thread(target=_watch, name="ghost-parent-watchdog", daemon=True)
    thread.start()
    return thread


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ghost-os-backend", description="GhostOS local runtime")
    parser.add_argument("--self-check", action="store_true", help="Verify bundled dependencies")
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    args = parser.parse_args(argv)

    if args.version:
        print(__version__)
        return
    if args.self_check:
        sys.exit(run_self_check())

    settings = GhostSettings()
    configure_logging(settings.log_level)
    register_runtime_secret(settings.get_api_key_plain())
    for secret in (settings.bridge_shared_token, settings.sidecar_token):
        if secret is not None:
            register_runtime_secret(secret.get_secret_value())

    # Double-check loopback invariant before passing to uvicorn
    safe_host = validate_loopback_host(settings.host)
    logger.info(
        "Starting GhostOS %s on http://%s:%s (provider=%s, model=%s, dry_run=%s)",
        __version__,
        safe_host,
        settings.port,
        settings.provider,
        settings.resolved_model,
        settings.dry_run,
    )

    from ghost_os.api.server import GhostRuntime, create_app

    runtime = GhostRuntime(settings=settings)
    app = create_app(runtime)
    config = uvicorn.Config(
        app,
        host=safe_host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        access_log=False,
        ws_ping_interval=20.0,
        ws_ping_timeout=20.0,
        lifespan="on",
    )
    server = uvicorn.Server(config)

    def request_shutdown() -> None:
        server.should_exit = True

    runtime.request_shutdown = request_shutdown
    if settings.parent_pid:
        start_parent_watchdog(settings.parent_pid, request_shutdown)

    try:
        server.run()
    except KeyboardInterrupt:
        logger.info("GhostOS server interrupted by user.")
    logger.info("GhostOS backend stopped cleanly.")


if __name__ == "__main__":
    main()
