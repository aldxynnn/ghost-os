"""Structured logging utilities with automatic API-key/token redaction."""

from __future__ import annotations

import logging
import re

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"),
    re.compile(
        r"(X-DroidPilot-Token\s*:\s*)([^\s,;]+)",
        re.IGNORECASE,
    ),
    re.compile(
        r"([?&]token=)([^&#\s]+)",
        re.IGNORECASE,
    ),
    re.compile(
        r"((?:api[_-]?key|token|secret|password)\s*[=:]\s*['\"]?)([^'\"\s,&;]{6,})",
        re.IGNORECASE,
    ),
)


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Scrub well-known credential tokens and registered runtime secrets from text."""
    sanitized = text
    for secret in extra_secrets:
        if secret and len(secret) >= 4:
            sanitized = sanitized.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        if pattern.groups >= 1:
            sanitized = pattern.sub(r"\1[REDACTED]", sanitized)
        else:
            sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized


class SecretRedactingFilter(logging.Filter):
    """Logging filter that ensures API keys are never written to stdout or files."""

    def __init__(self) -> None:
        super().__init__()
        self._runtime_secrets: set[str] = set()

    def register_secret(self, secret: str | None) -> None:
        """Track an active secret value so even non-standard key formats are scrubbed."""
        if secret and len(secret.strip()) >= 4:
            self._runtime_secrets.add(secret.strip())

    def filter(self, record: logging.LogRecord) -> bool:
        extras = tuple(self._runtime_secrets)
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg, extras)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v, extras) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a, extras) if isinstance(a, str) else a for a in record.args
                )
        return True


_REDACT_FILTER = SecretRedactingFilter()


def register_runtime_secret(secret: str | None) -> None:
    """Register a dynamic secret (e.g. updated via Settings) with the global log filter."""
    _REDACT_FILTER.register_secret(secret)


def configure_logging(level: str = "INFO") -> None:
    """Configure clean, timestamped, secret-safe logging."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
                datefmt="%H:%M:%S",
            )
        )
        root.addHandler(handler)
    for handler in root.handlers:
        if _REDACT_FILTER not in handler.filters:
            handler.addFilter(_REDACT_FILTER)
    # Silence noisy HTTP header logging
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
