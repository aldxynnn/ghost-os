"""Local Ollama model auto-detection (`GET /api/tags`) and smart model recommendation."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlsplit, urlunsplit

import httpx

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_ROOT = "http://127.0.0.1:11434"

OllamaDiagnosticCode = Literal[
    "ok",
    "invalid_url",
    "connection_refused",
    "timeout",
    "http_error",
    "invalid_response",
    "no_models_installed",
    "model_not_pulled",
    "model_is_embedding",
]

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


@dataclass(frozen=True)
class OllamaConnectionCheck:
    """Actionable diagnostics returned by `POST /api/ollama/test`."""

    ok: bool
    diagnostic_code: OllamaDiagnosticCode
    title: str
    detail: str
    hint: str | None = None
    root_url: str = DEFAULT_OLLAMA_ROOT
    requested_model: str | None = None
    recommended: str | None = None
    available_models: list[str] = field(default_factory=list)
    latency_ms: float | None = None
    ipv6_warning: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "diagnostic_code": self.diagnostic_code,
            "title": self.title,
            "detail": self.detail,
            "hint": self.hint,
            "root_url": self.root_url,
            "requested_model": self.requested_model,
            "recommended": self.recommended,
            "available_models": list(self.available_models),
            "latency_ms": self.latency_ms,
            "ipv6_warning": self.ipv6_warning,
        }


def _uses_localhost_hostname(url: str) -> bool:
    try:
        return (urlsplit(url).hostname or "").lower() == "localhost"
    except ValueError:
        return False


async def test_ollama_connection(
    base_url: str | None = None,
    *,
    model: str | None = None,
    timeout_seconds: float = 3.5,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OllamaConnectionCheck:
    """Run a diagnostic check distinguishing daemon offline vs IPv6 localhost vs missing model."""
    requested = (model or "").strip() or None
    try:
        root = ollama_root_from_base_url(base_url)
    except OllamaDiscoveryError as exc:
        return OllamaConnectionCheck(
            ok=False,
            diagnostic_code="invalid_url",
            title="URL Ollama tidak valid",
            detail=str(exc),
            hint="Gunakan default IPv4: http://127.0.0.1:11434/v1",
            root_url=str(base_url or ""),
            requested_model=requested,
        )

    ipv6_warning = _uses_localhost_hostname(root)
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds, transport=transport) as client:
            response = await client.get(f"{root}/api/tags")
    except httpx.TimeoutException:
        elapsed = round((time.perf_counter() - started) * 1000.0, 1)
        return OllamaConnectionCheck(
            ok=False,
            diagnostic_code="timeout",
            title="Koneksi Ollama timeout",
            detail=f"Ollama di {root} tidak merespons dalam {timeout_seconds:.1f} detik.",
            hint="Pastikan daemon Ollama tidak sedang macet atau memuat model sangat besar.",
            root_url=root,
            requested_model=requested,
            latency_ms=elapsed,
            ipv6_warning=ipv6_warning,
        )
    except httpx.HTTPError:
        elapsed = round((time.perf_counter() - started) * 1000.0, 1)
        hint = (
            "Hostname `localhost` di Windows dapat resolve ke IPv6 (::1). "
            "Ganti ke http://127.0.0.1:11434/v1 atau jalankan `ollama serve`."
            if ipv6_warning
            else "Jalankan aplikasi Ollama atau ketik `ollama serve` di terminal, lalu coba lagi."
        )
        return OllamaConnectionCheck(
            ok=False,
            diagnostic_code="connection_refused",
            title="Ollama belum menyala",
            detail=f"Tidak dapat terhubung ke {root}/api/tags (connection refused).",
            hint=hint,
            root_url=root,
            requested_model=requested,
            latency_ms=elapsed,
            ipv6_warning=ipv6_warning,
        )

    elapsed = round((time.perf_counter() - started) * 1000.0, 1)
    if response.status_code != 200:
        return OllamaConnectionCheck(
            ok=False,
            diagnostic_code="http_error",
            title=f"Ollama HTTP {response.status_code}",
            detail=f"Endpoint {root}/api/tags merespons status HTTP {response.status_code}.",
            hint="Periksa apakah port 11434 dipakai oleh layanan lain atau reverse proxy.",
            root_url=root,
            requested_model=requested,
            latency_ms=elapsed,
            ipv6_warning=ipv6_warning,
        )

    try:
        models = parse_tags_payload(response.json())
    except ValueError:
        return OllamaConnectionCheck(
            ok=False,
            diagnostic_code="invalid_response",
            title="Respons bukan JSON valid",
            detail=f"Layanan di {root}/api/tags tidak mengembalikan format katalog Ollama.",
            hint="Pastikan Base URL mengarah ke server Ollama (default http://127.0.0.1:11434/v1).",
            root_url=root,
            requested_model=requested,
            latency_ms=elapsed,
            ipv6_warning=ipv6_warning,
        )

    chat_models = [m for m in models if not m.is_embedding]
    chat_names = [m.name for m in chat_models]
    recommended = pick_recommended_model(models, requested)

    if not chat_models:
        pull_target = requested or "qwen2.5:7b-instruct"
        return OllamaConnectionCheck(
            ok=False,
            diagnostic_code="no_models_installed",
            title="Belum ada model chat terpasang",
            detail=(
                f"Ollama aktif di {root} ({elapsed:.0f} ms), namun belum ada model chat lokal."
            ),
            hint=f"Jalankan `ollama pull {pull_target}` di terminal lalu klik Test Connection.",
            root_url=root,
            requested_model=requested,
            recommended=None,
            available_models=[],
            latency_ms=elapsed,
            ipv6_warning=ipv6_warning,
        )

    if requested:
        target_norm = normalize_model_name(requested)
        matched_all = next(
            (m for m in models if normalize_model_name(m.name) == target_norm), None
        )
        if matched_all is None:
            return OllamaConnectionCheck(
                ok=False,
                diagnostic_code="model_not_pulled",
                title=f"Model '{requested}' belum di-pull",
                detail=(
                    f"Ollama aktif ({elapsed:.0f} ms, {len(chat_names)} model tersedia), "
                    f"tetapi '{requested}' tidak ditemukan di lokal."
                ),
                hint=(
                    f"Jalankan `ollama pull {requested}` atau pilih model terpasang "
                    f"({recommended or chat_names[0]})."
                ),
                root_url=root,
                requested_model=requested,
                recommended=recommended,
                available_models=chat_names,
                latency_ms=elapsed,
                ipv6_warning=ipv6_warning,
            )
        if matched_all.is_embedding:
            return OllamaConnectionCheck(
                ok=False,
                diagnostic_code="model_is_embedding",
                title=f"Model '{matched_all.name}' khusus embedding",
                detail="Model embedding tidak mendukung chat completions untuk agent planning.",
                hint=f"Pilih model chat seperti `{recommended or chat_names[0]}`.",
                root_url=root,
                requested_model=requested,
                recommended=recommended,
                available_models=chat_names,
                latency_ms=elapsed,
                ipv6_warning=ipv6_warning,
            )
        return OllamaConnectionCheck(
            ok=True,
            diagnostic_code="ok",
            title=f"Terhubung · {matched_all.name} siap",
            detail=(
                f"Ollama merespons di {root} dalam {elapsed:.0f} ms "
                f"({len(chat_names)} model chat terpasang)."
            ),
            hint=(
                "Rekomendasi: ganti `localhost` ke `127.0.0.1` agar kebal IPv6 ::1 di Windows."
                if ipv6_warning
                else None
            ),
            root_url=root,
            requested_model=matched_all.name,
            recommended=recommended,
            available_models=chat_names,
            latency_ms=elapsed,
            ipv6_warning=ipv6_warning,
        )

    return OllamaConnectionCheck(
        ok=True,
        diagnostic_code="ok",
        title=f"Terhubung · {len(chat_names)} model siap",
        detail=f"Ollama aktif di {root} ({elapsed:.0f} ms). Rekomendasi: {recommended}.",
        hint=(
            "Rekomendasi: ganti `localhost` ke `127.0.0.1` agar kebal IPv6 ::1 di Windows."
            if ipv6_warning
            else None
        ),
        root_url=root,
        requested_model=recommended,
        recommended=recommended,
        available_models=chat_names,
        latency_ms=elapsed,
        ipv6_warning=ipv6_warning,
    )
