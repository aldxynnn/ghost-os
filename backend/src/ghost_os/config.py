"""Application settings with strict local-only bind and secret protection."""

from __future__ import annotations

from ipaddress import ip_address
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["mock", "ollama", "gemini", "openai"]

DEFAULT_PROVIDER_BASE_URLS: dict[ProviderName, str] = {
    "mock": "local://mock",
    "ollama": "http://127.0.0.1:11434/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openai": "https://api.openai.com/v1",
}

DEFAULT_PROVIDER_MODELS: dict[ProviderName, str] = {
    "mock": "ghost-mock-v1",
    "ollama": "qwen2.5:7b-instruct",
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
}

ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

MOCK_MODEL_ID = DEFAULT_PROVIDER_MODELS["mock"]


def validate_loopback_host(host: str) -> str:
    """Enforce local-only binding. Rejects 0.0.0.0, LAN IPs, and external interfaces."""
    normalized = host.strip().lower()
    if normalized in ALLOWED_LOOPBACK_HOSTS:
        return "127.0.0.1" if normalized == "localhost" else normalized
    try:
        parsed = ip_address(normalized)
    except ValueError as exc:
        raise ValueError(
            f"Refusing non-loopback host '{host}'. GhostOS only binds to 127.0.0.1 or ::1."
        ) from exc
    if not parsed.is_loopback:
        raise ValueError(
            f"Refusing non-loopback host '{host}'. GhostOS enforces local-only security."
        )
    return str(parsed)


class GhostSettings(BaseSettings):
    """Runtime settings sourced from environment variables or `.env`."""

    model_config = SettingsConfigDict(
        env_prefix="GHOST_",
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    host: str = Field(default="127.0.0.1", description="Local loopback interface only.")
    port: int = Field(default=8765, ge=1024, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    provider: ProviderName = "mock"
    base_url: str = ""
    model: str = ""
    api_key: SecretStr | None = None

    max_steps: int = Field(default=15, ge=1, le=50)
    step_delay_ms: int = Field(default=250, ge=0, le=5000)
    enable_vision_fallback: bool = True
    enable_local_popup_interceptor: bool = True
    enable_start_state_normalizer: bool = True
    dry_run: bool = False

    uia_max_depth: int = Field(default=8, ge=1, le=20)
    uia_max_nodes: int = Field(default=160, ge=10, le=500)
    vision_max_width: int = Field(default=1280, ge=320, le=2560)
    vision_quality: int = Field(default=68, ge=20, le=95)

    bridge_shared_token: SecretStr | None = None

    # Optional local storage overrides (defaults to %APPDATA%/GhostOS/{skills,history})
    skills_dir: str | None = None
    history_dir: str | None = None
    capture_history_thumbnails: bool = False

    # Packaged desktop sidecar integration (set by the Electron main process)
    sidecar_token: SecretStr | None = None
    parent_pid: int | None = Field(default=None, ge=1)

    @field_validator("host")
    @classmethod
    def _enforce_loopback(cls, value: str) -> str:
        return validate_loopback_host(value)

    @field_validator("parent_pid", mode="before")
    @classmethod
    def _empty_pid_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("api_key", "bridge_shared_token", "sidecar_token", mode="before")
    @classmethod
    def _empty_secret_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def resolved_base_url(self) -> str:
        """Return explicit base URL or sensible provider default."""
        cleaned = self.base_url.strip().rstrip("/")
        return cleaned if cleaned else DEFAULT_PROVIDER_BASE_URLS[self.provider]

    @property
    def resolved_model(self) -> str:
        """Return explicit model name or provider default.

        Never leaks the offline mock model id into a real provider (e.g. Ollama).
        """
        cleaned = self.model.strip()
        if self.provider != "mock" and cleaned == MOCK_MODEL_ID:
            cleaned = ""
        if self.provider == "mock":
            return MOCK_MODEL_ID
        return cleaned if cleaned else DEFAULT_PROVIDER_MODELS[self.provider]

    @property
    def has_api_key(self) -> bool:
        """True when a non-empty API key is configured (without revealing its value)."""
        return self.api_key is not None and bool(self.api_key.get_secret_value().strip())

    def get_api_key_plain(self) -> str | None:
        """Internal accessor for outbound Authorization header construction."""
        if self.api_key is None:
            return None
        val = self.api_key.get_secret_value().strip()
        return val or None

    def masked_api_key(self) -> str | None:
        """Return safe redacted representation for UI telemetry only."""
        plain = self.get_api_key_plain()
        if not plain:
            return None
        if len(plain) <= 8:
            return "••••"
        return f"{plain[:3]}••••{plain[-4:]}"

    def public_summary(self) -> dict[str, object]:
        """Safe dictionary guaranteed free of plaintext secrets."""
        return {
            "host": self.host,
            "port": self.port,
            "provider": self.provider,
            "base_url": self.resolved_base_url,
            "model": self.resolved_model,
            "has_api_key": self.has_api_key,
            "api_key_preview": self.masked_api_key(),
            "max_steps": self.max_steps,
            "step_delay_ms": self.step_delay_ms,
            "enable_vision_fallback": self.enable_vision_fallback,
            "enable_local_popup_interceptor": self.enable_local_popup_interceptor,
            "enable_start_state_normalizer": self.enable_start_state_normalizer,
            "dry_run": self.dry_run,
            "uia_max_depth": self.uia_max_depth,
            "uia_max_nodes": self.uia_max_nodes,
        }
