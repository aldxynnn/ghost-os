"""Local Ollama model auto-detection (`GET /api/tags`) and smart model recommendation."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_ROOT = "http://localhost:11434"

# Ordered preference for instruction-following chat/agent models (earlier = better default)
PREFERRED_MODEL_FAMILIES: tuple[str, ...] = (
    "qwen3",
    "qwen2.5",
    "llama3.3",
    "llama3.2",
    "llama3.1",
    "gemma3",
    "mistral-small",
    "mistral",
    "phi4",
    "llama3",
    "gemma2",
    "phi3",
    "deepseek",
)

_EMBEDDING_HINTS: tuple[str, ...] = ("embed", "bge-", "minilm", "e5-", "rerank")
_EMBEDDING_FAMILIES: frozenset[str] = frozenset({"bert", "nomic-bert", "xlm-roberta"})


class OllamaDiscoveryError(RuntimeError):
    """Raised when an Ollama base URL cannot be safely parsed."""


@dataclass(frozen=True)
class OllamaModel:
    """Single locally installed Ollama model."""

    name: str
    size_bytes: int = 0
    family: str = ""
    parameter_size: str = ""
    quantization: str = ""
    modified_at: str = ""
    is_embedding: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "size_bytes": self.size_bytes,
            "family": self.family,
            "parameter_size": self.parameter_size,
            "quantization": self.quantization,
            "modified_at": self.modified_at,
            "is_embedding": self.is_embedding,
        }


@dataclass(frozen=True)
class OllamaDiscovery:
    """Result of probing a local Ollama daemon."""

    available: bool
    root_url: str
    models: list[OllamaModel] = field(default_factory=list)
    recommended: str | None = None
    error: str | None = None

    @property
    def chat_models(self) -> list[OllamaModel]:
        return [m for m in self.models if not m.is_embedding]

    def has_model(self, name: str | None) -> bool:
        if not name:
            return False
        target = normalize_model_name(name)
        return any(normalize_model_name(m.name) == target for m in self.models)

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "root_url": self.root_url,
            "models": [m.to_dict() for m in self.models],
            "chat_models": [m.name for m in self.chat_models],
            "recommended": self.recommended,
            "error": self.error,
        }


def normalize_model_name(name: str) -> str:
    """Treat `llama3.2` and `llama3.2:latest` as the same Ollama model."""
    cleaned = name.strip().lower()
    if ":" not in cleaned:
        return f"{cleaned}:latest"
    return cleaned


def ollama_root_from_base_url(base_url: str | None) -> str:
    """Convert an OpenAI-compatible URL (`.../v1`) into the native Ollama API root."""
    raw = (base_url or "").strip() or DEFAULT_OLLAMA_ROOT
    parts = urlsplit(raw)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise OllamaDiscoveryError(f"Unsupported Ollama URL '{raw}'. Use http(s)://host:port.")
    path = parts.path.rstrip("/")
    for suffix in ("/v1/chat/completions", "/v1", "/api"):
        if path.endswith(suffix):
            path = path[: -len(suffix)]
            break
    return urlunsplit((parts.scheme, parts.netloc, path.rstrip("/"), "", ""))


def _is_embedding_model(name: str, family: str, families: list[str]) -> bool:
    lowered = name.lower()
    if any(hint in lowered for hint in _EMBEDDING_HINTS):
        return True
    fams = {family.lower(), *(f.lower() for f in families)}
    return bool(fams & _EMBEDDING_FAMILIES)


def _parse_modified(value: str) -> float:
    if not value:
        return 0.0
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def pick_recommended_model(models: list[OllamaModel], preferred: str | None = None) -> str | None:
    """Choose the best chat-capable local model, honoring an installed preferred model."""
    if preferred:
        target = normalize_model_name(preferred)
        for model in models:
            if normalize_model_name(model.name) == target and not model.is_embedding:
                return model.name

    candidates = [m for m in models if not m.is_embedding]
    if not candidates:
        return None

    def rank(model: OllamaModel) -> tuple[int, float]:
        lowered = model.name.lower()
        family_rank = len(PREFERRED_MODEL_FAMILIES)
        for idx, prefix in enumerate(PREFERRED_MODEL_FAMILIES):
            if lowered.startswith(prefix):
                family_rank = idx
                break
        # Lower family rank first, then most recently pulled
        return (family_rank, -_parse_modified(model.modified_at))

    return sorted(candidates, key=rank)[0].name


def parse_tags_payload(payload: dict[str, Any]) -> list[OllamaModel]:
    """Parse the JSON body returned by Ollama `GET /api/tags`."""
    parsed: list[OllamaModel] = []
    for item in payload.get("models") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("model") or "").strip()
        if not name:
            continue
        details = item.get("details") if isinstance(item.get("details"), dict) else {}
        family = str(details.get("family") or "")
        families_raw = details.get("families")
        families = [str(f) for f in families_raw] if isinstance(families_raw, list) else []
        parsed.append(
            OllamaModel(
                name=name,
                size_bytes=int(item.get("size") or 0),
                family=family,
                parameter_size=str(details.get("parameter_size") or ""),
                quantization=str(details.get("quantization_level") or ""),
                modified_at=str(item.get("modified_at") or ""),
                is_embedding=_is_embedding_model(name, family, families),
            )
        )
    return sorted(parsed, key=lambda m: m.name.lower())


async def discover_ollama_models(
    base_url: str | None = None,
    *,
    preferred: str | None = None,
    timeout_seconds: float = 2.5,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OllamaDiscovery:
    """Probe `GET {root}/api/tags` and return installed models plus a recommended default."""
    try:
        root = ollama_root_from_base_url(base_url)
    except OllamaDiscoveryError as exc:
        return OllamaDiscovery(available=False, root_url=str(base_url or ""), error=str(exc))

    try:
        async with httpx.AsyncClient(timeout=timeout_seconds, transport=transport) as client:
            response = await client.get(f"{root}/api/tags")
    except httpx.HTTPError as exc:
        logger.debug("Ollama not reachable at %s: %s", root, exc)
        return OllamaDiscovery(
            available=False,
            root_url=root,
            error=f"Ollama tidak terdeteksi di {root}. Jalankan `ollama serve` lalu coba lagi.",
        )

    if response.status_code != 200:
        return OllamaDiscovery(
            available=False,
            root_url=root,
            error=f"Ollama merespons HTTP {response.status_code} pada /api/tags.",
        )

    try:
        models = parse_tags_payload(response.json())
    except ValueError:
        return OllamaDiscovery(
            available=False, root_url=root, error="Respons /api/tags bukan JSON yang valid."
        )

    return OllamaDiscovery(
        available=True,
        root_url=root,
        models=models,
        recommended=pick_recommended_model(models, preferred),
        error=None if models else "Ollama aktif tetapi belum ada model. Jalankan `ollama pull`.",
    )
