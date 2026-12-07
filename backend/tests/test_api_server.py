"""Tests for local-only security invariants, secret redaction, REST, and WebSocket server."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from ghost_os.api.server import GhostRuntime, create_app
from ghost_os.config import GhostSettings, validate_loopback_host
from ghost_os.logging_utils import SecretRedactingFilter, redact_secrets


@pytest.mark.parametrize("bad_host", ["0.0.0.0", "192.168.1.10", "10.0.0.2", "example.com"])
def test_loopback_host_validator_rejects_non_local_interfaces(bad_host: str) -> None:
    with pytest.raises(ValueError, match="non-loopback"):
        validate_loopback_host(bad_host)


def test_loopback_host_validator_accepts_loopback_values() -> None:
    assert validate_loopback_host("127.0.0.1") == "127.0.0.1"
    assert validate_loopback_host("localhost") == "127.0.0.1"
    assert validate_loopback_host("::1") == "::1"


def test_secret_redaction_masks_api_keys_and_runtime_secrets() -> None:
    text = "Authorization: Bearer sk-live-abcdef1234567890 api_key=AIzaSyDUMMYKEY123456789012345"
    scrubbed = redact_secrets(text)
    assert "sk-live-abcdef1234567890" not in scrubbed
    assert "AIzaSyDUMMYKEY123456789012345" not in scrubbed

    log_filter = SecretRedactingFilter()
    log_filter.register_secret("custom-secret-token-xyz")
    record = logging.LogRecord(
        name="ghost",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Failed using custom-secret-token-xyz",
        args=(),
        exc_info=None,
    )
    assert log_filter.filter(record) is True
    assert "custom-secret-token-xyz" not in record.msg
    assert "[REDACTED]" in record.msg


def test_rest_health_config_never_leaks_api_key() -> None:
    settings = GhostSettings(host="127.0.0.1", provider="mock", step_delay_ms=0, dry_run=True)
    app = create_app(GhostRuntime(settings=settings))
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["host"] == "127.0.0.1"

    secret_val = "sk-proj-neverReturnThisInResponse987654"
    patch = client.patch(
        "/api/config",
        json={"provider": "openai", "api_key": secret_val, "model": "gpt-4o-mini"},
    )
    assert patch.status_code == 200
    body_text = patch.text
    assert secret_val not in body_text
    cfg = patch.json()["config"]
    assert cfg["has_api_key"] is True
    assert cfg["api_key_preview"].startswith("sk-")
    assert "••••" in cfg["api_key_preview"]

    scenarios = client.get("/api/scenarios")
    assert scenarios.status_code == 200
    assert len(scenarios.json()["scenarios"]) >= 3


def test_ws_hud_validates_pydantic_payload_and_handles_ping() -> None:
    settings = GhostSettings(host="127.0.0.1", provider="mock", step_delay_ms=0, dry_run=True)
    app = create_app(GhostRuntime(settings=settings))
    client = TestClient(app)

    with client.websocket_connect("/ws/hud") as ws:
        initial = ws.receive_json()
        assert initial["type"] == "state_update"
        assert initial["phase"] == "IDLE"

        ws.send_json({"type": "ping", "ts": 1234.5})
        pong = ws.receive_json()
        assert pong["type"] == "pong"
        assert pong["ts"] == 1234.5

        # Invalid payload rejected by Pydantic
        ws.send_json({"type": "start_task", "prompt": "   "})
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["code"] == "invalid_ws_payload"


def test_ws_bridge_handshake_over_websocket() -> None:
    settings = GhostSettings(host="127.0.0.1", provider="mock", step_delay_ms=0, dry_run=True)
    app = create_app(GhostRuntime(settings=settings))
    client = TestClient(app)

    with client.websocket_connect("/ws/bridge") as ws:
        ws.send_json(
            {
                "type": "bridge_handshake",
                "device": {
                    "device_id": "android-test-01",
                    "display_name": "Pixel Test",
                    "platform": "android",
                    "capabilities": ["auto_act", "safety_gate"],
                },
            }
        )
        ack = ws.receive_json()
        assert ack["type"] == "bridge_handshake_ack"
        assert ack["accepted"] is True

        devices = client.get("/api/bridge/devices").json()["devices"]
        assert len(devices) == 1
        assert devices[0]["device_id"] == "android-test-01"
