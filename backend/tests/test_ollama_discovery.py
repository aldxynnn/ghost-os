"""Unit tests for local Ollama auto-detection, mock-model leak prevention, and sidecar shutdown."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from ghost_os.__main__ import run_self_check
from ghost_os.api.server import GhostRuntime, create_app
from ghost_os.config import DEFAULT_PROVIDER_MODELS, MOCK_MODEL_ID, GhostSettings
from ghost_os.planner.llm_planner import LLMPlanner
from ghost_os.planner.ollama_discovery import (
    OllamaDiscoveryError,
    discover_ollama_models,
    ollama_root_from_base_url,
    parse_tags_payload,
    pick_recommended_model,
)


def _sample_tags_payload() -> dict[str, object]:
    return {
        "models": [
            {
                "name": "nomic-embed-text:latest",
                "size": 274_000_000,
                "modified_at": "2026-12-01T10:00:00Z",
                "details": {"family": "nomic-bert", "parameter_size": "137M"},
            },
            {
                "name": "llama3.2:latest",
                "size": 2_000_000_000,
                "modified_at": "2026-11-20T10:00:00Z",
                "details": {
                    "family": "llama",
                    "parameter_size": "3.2B",
                    "quantization_level": "Q4_K_M",
                },
            },
            {
                "name": "qwen3:8b",
                "size": 5_200_000_000,
                "modified_at": "2026-12-05T12:00:00Z",
                "details": {
                    "family": "qwen3",
                    "parameter_size": "8.2B",
                    "quantization_level": "Q4_K_M",
                },
            },
        ]
    }


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, "http://localhost:11434"),
        ("", "http://localhost:11434"),
        ("http://localhost:11434/v1", "http://localhost:11434"),
        ("http://127.0.0.1:11434/v1/", "http://127.0.0.1:11434"),
        ("http://localhost:11434/v1/chat/completions", "http://localhost:11434"),
        ("https://ollama.local/proxy/v1", "https://ollama.local/proxy"),
    ],
)
def test_ollama_root_from_base_url_normalizes_suffixes(raw: str | None, expected: str) -> None:
    assert ollama_root_from_base_url(raw) == expected


def test_ollama_root_from_base_url_rejects_non_http() -> None:
    with pytest.raises(OllamaDiscoveryError):
        ollama_root_from_base_url("file:///etc/passwd")
    with pytest.raises(OllamaDiscoveryError):
        ollama_root_from_base_url("local://mock")


def test_parse_tags_and_recommend_skips_embedding_models() -> None:
    models = parse_tags_payload(_sample_tags_payload())
    assert len(models) == 3
    embed = next(m for m in models if m.name == "nomic-embed-text:latest")
    assert embed.is_embedding is True

    # Prefers qwen3 over llama3.2 and ignores embedding models
    assert pick_recommended_model(models) == "qwen3:8b"
    # Honors installed preferred model (even without explicit :latest tag)
    assert pick_recommended_model(models, preferred="llama3.2") == "llama3.2:latest"
    # Does not select an embedding model even if passed as preferred
    assert pick_recommended_model(models, preferred="nomic-embed-text:latest") == "qwen3:8b"


async def test_discover_ollama_models_handles_success_and_offline() -> None:
    async def ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json=_sample_tags_payload())

    found = await discover_ollama_models(
        "http://localhost:11434/v1", transport=httpx.MockTransport(ok_handler)
    )
    assert found.available is True
    assert found.recommended == "qwen3:8b"
    assert [m.name for m in found.chat_models] == ["llama3.2:latest", "qwen3:8b"]

    async def fail_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    offline = await discover_ollama_models(
        "http://localhost:11434/v1", transport=httpx.MockTransport(fail_handler)
    )
    assert offline.available is False
    assert offline.models == []
    assert offline.recommended is None
    assert offline.error is not None


def test_non_mock_providers_never_fall_back_to_ghost_mock_v1() -> None:
    for provider in ("ollama", "gemini", "openai"):
        settings = GhostSettings(provider=provider, model=MOCK_MODEL_ID)  # type: ignore[arg-type]
        assert settings.resolved_model != MOCK_MODEL_ID
        assert settings.resolved_model == DEFAULT_PROVIDER_MODELS[provider]

        planner = LLMPlanner(provider=provider, model=MOCK_MODEL_ID)  # type: ignore[arg-type]
        assert planner.model != MOCK_MODEL_ID


def test_api_ollama_models_and_auto_select_on_provider_switch() -> None:
    async def ok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_sample_tags_payload())

    settings = GhostSettings(host="127.0.0.1", provider="mock", dry_run=True)
    runtime = GhostRuntime(settings=settings, http_transport=httpx.MockTransport(ok_handler))
    client = TestClient(create_app(runtime))

    resp = client.get("/api/ollama/models")
    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is True
    assert body["recommended"] == "qwen3:8b"
    assert "nomic-embed-text:latest" not in body["chat_models"]

    # Switching from mock -> ollama even with stale ghost-mock-v1 auto-selects qwen3:8b
    patch = client.patch(
        "/api/config",
        json={"provider": "ollama", "model": MOCK_MODEL_ID},
    )
    assert patch.status_code == 200
    cfg = patch.json()["config"]
    assert cfg["provider"] == "ollama"
    assert cfg["model"] == "qwen3:8b"
    assert cfg["model"] != MOCK_MODEL_ID

    # Explicit installed model choice is preserved
    patch2 = client.patch(
        "/api/config",
        json={"provider": "ollama", "model": "llama3.2:latest"},
    )
    assert patch2.status_code == 200
    assert patch2.json()["config"]["model"] == "llama3.2:latest"


def test_internal_sidecar_shutdown_endpoint_enforces_token() -> None:
    # Disabled when no sidecar_token configured
    plain_client = TestClient(create_app(GhostRuntime(settings=GhostSettings(provider="mock"))))
    assert plain_client.post("/api/internal/shutdown").status_code == 404

    # Enforces token when configured
    called: list[bool] = []
    rt = GhostRuntime(
        settings=GhostSettings(provider="mock", sidecar_token=SecretStr("tok-secret-123"))
    )
    rt.request_shutdown = lambda: called.append(True)
    client = TestClient(create_app(rt))

    assert client.post("/api/internal/shutdown").status_code == 403
    assert (
        client.post(
            "/api/internal/shutdown", headers={"X-Ghost-Sidecar-Token": "wrong"}
        ).status_code
        == 403
    )
    ok = client.post("/api/internal/shutdown", headers={"X-Ghost-Sidecar-Token": "tok-secret-123"})
    assert ok.status_code == 200
    assert ok.json()["status"] == "shutting_down"


def test_self_check_succeeds() -> None:
    assert run_self_check() == 0
