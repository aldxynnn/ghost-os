"""CLI entry point (`python -m ghost_os`) enforcing strict 127.0.0.1 loopback binding."""

from __future__ import annotations

import logging
import sys

import uvicorn

from ghost_os.config import GhostSettings, validate_loopback_host
from ghost_os.logging_utils import configure_logging, register_runtime_secret


def main() -> None:
    settings = GhostSettings()
    configure_logging(settings.log_level)
    register_runtime_secret(settings.get_api_key_plain())
    if settings.bridge_shared_token is not None:
        register_runtime_secret(settings.bridge_shared_token.get_secret_value())

    # Double-check loopback invariant before passing to uvicorn
    safe_host = validate_loopback_host(settings.host)
    logger = logging.getLogger("ghost_os")
    logger.info(
        "Starting GhostOS local server on http://%s:%s (provider=%s, model=%s, dry_run=%s)",
        safe_host,
        settings.port,
        settings.provider,
        settings.resolved_model,
        settings.dry_run,
    )

    try:
        uvicorn.run(
            "ghost_os.api.server:create_app",
            factory=True,
            host=safe_host,
            port=settings.port,
            log_level=settings.log_level.lower(),
            access_log=False,
            ws_ping_interval=20.0,
            ws_ping_timeout=20.0,
        )
    except KeyboardInterrupt:
        logger.info("GhostOS server interrupted by user.")
        sys.exit(0)


if __name__ == "__main__":
    main()
