"""Unit & integration tests for DroidPilot v3.1 live loopback bridge, ADB forwarder & security."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest

from ghost_os.bridge.droidpilot_bridge import (
    DEFAULT_MOCK_ANDROID_SKILLS,
    DROIDPILOT_TOKEN_HEADER,
    MESH_PROTOCOL_VERSION,
    DroidPilotArtifactMode,
    DroidPilotArtifactStatus,
    DroidPilotBridgeClient,
    DroidPilotRunMode,
    MockDroidPilotServer,
    RemoteSafetyEvent,
    generate_mesh_token,
    sanitize_ws_url,
    setup_adb_forward,
    validate_droidpilot_endpoint,
)
from ghost_os.logging_utils import SecretRedactingFilter


@pytest.mark.parametrize(
    "bad_host",
    ["0.0.0.0", "192.168.1.42", "10.0.0.5", "172.16.0.9", "evil.example.com"],
)
def test_droidpilot_endpoint_rejects_non_loopback_hosts(bad_host: str) -> None:
    with pytest.raises(ValueError, match="non-loopback"):
        validate_droidpilot_endpoint(host=bad_host, port=8765)

    with pytest.raises(ValueError, match="non-loopback"):
        DroidPilotBridgeClient(host=bad_host, port=8765)

    with pytest.raises(ValueError, match="non-loopback"):
        DroidPilotBridgeClient(url=f"ws://{bad_host}:8765")


@pytest.mark.parametrize("bad_url", ["http://127.0.0.1:8765", "https://localhost:8765", "wss://127.0.0.1:8765"])
def test_droidpilot_endpoint_rejects_non_ws_schemes(bad_url: str) -> None:
    with pytest.raises(ValueError, match="ws://"):
        validate_droidpilot_endpoint(url=bad_url)


def test_droidpilot_endpoint_accepts_loopback_hosts() -> None:
    assert validate_droidpilot_endpoint(host="127.0.0.1", port=8765) == ("127.0.0.1", 8765)
    assert validate_droidpilot_endpoint(host="localhost", port=8766) == ("127.0.0.1", 8766)
    assert validate_droidpilot_endpoint(host="::1", port=8765) == ("::1", 8765)
    assert (
        sanitize_ws_url("ws://127.0.0.1:8765?token=super-secret-192-bit-token-value")
        == "ws://127.0.0.1:8765"
    )


async def test_handshake_ping_mesh_parses_v31_and_available_skills() -> None:
    token = generate_mesh_token()
    async with MockDroidPilotServer(token=token, step_delay_s=0.01) as server:
        client = DroidPilotBridgeClient(host="127.0.0.1", port=server.port, token=token)
        try:
            handshake = await client.connect(auto_ping=True)
            assert handshake is not None
            assert handshake.type == "MESH_HANDSHAKE"
            assert handshake.accepted is True
            assert handshake.protocol_version == MESH_PROTOCOL_VERSION
            assert handshake.mesh_handshake.device == "android"
            assert handshake.mesh_handshake.app_version == "3.0.0"
            assert handshake.mesh_handshake.protocol_version == "3.1"
            assert handshake.mesh_handshake.accessibility_ready is True
            assert handshake.mesh_handshake.guardian_enabled is True
            assert len(handshake.mesh_handshake.available_skills) == len(
                DEFAULT_MOCK_ANDROID_SKILLS
            )
            assert handshake.mesh_handshake.available_skills[0].id == 42
            assert handshake.mesh_handshake.available_skills[0].name == "compare_marketplace_prices"
            assert handshake.mesh_handshake.available_skills[0].parameter_keys == [
                "query",
                "budget",
            ]

            # Verify exact outbound PING_MESH JSON contract
            ping_frames = [m for m in server.received_messages if m.get("type") == "PING_MESH"]
            assert len(ping_frames) == 1
            assert "requestId" in ping_frames[0]
            assert "correlationId" in ping_frames[0]
        finally:
            await client.disconnect()


async def test_token_auth_rejects_wrong_token_and_never_leaks_in_logs_or_status(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_token = "dp_192bit_UltraSecretTokenValue_NeverLogThis_99887766"
    redact_filter = SecretRedactingFilter()
    redact_filter.register_secret(secret_token)
    caplog.handler.addFilter(redact_filter)

    async with MockDroidPilotServer(token=secret_token, step_delay_s=0.01) as server:
        # 1. Wrong token rejected cleanly with ConnectionError
        bad_client = DroidPilotBridgeClient(
            host="127.0.0.1", port=server.port, token="wrong-token-value-123456"
        )
        with pytest.raises(ConnectionError):
            await bad_client.connect(auto_ping=True)
        assert "wrong-token-value-123456" not in (bad_client.last_error or "")

        # 2. Valid token connects and never leaks in logs or public_status()
        with caplog.at_level(logging.DEBUG):
            client = DroidPilotBridgeClient(host="127.0.0.1", port=server.port, token=secret_token)
            try:
                await client.connect(auto_ping=True)
                status = client.public_status()
                assert status["connected"] is True
                assert status["has_token"] is True
                assert secret_token not in str(status)
                assert secret_token not in client.safe_endpoint
            finally:
                await client.disconnect()

    for record in caplog.records:
        rendered = record.getMessage()
        assert secret_token not in rendered
        assert "wrong-token-value-123456" not in rendered


async def test_header_only_token_authentication_accepted() -> None:
    """DroidPilot v3.1 accepts `X-DroidPilot-Token` header as well as `?token=` query."""
    from websockets.asyncio.client import connect as ws_connect

    token = generate_mesh_token()
    async with (
        MockDroidPilotServer(token=token, step_delay_s=0.01) as server,
        ws_connect(
            server.safe_endpoint,
            additional_headers={DROIDPILOT_TOKEN_HEADER: token},
            proxy=None,
        ) as ws,
    ):
        await ws.send('{"type":"PING_MESH","requestId":"r1","correlationId":"c1"}')
        raw = await ws.recv()
        assert '"MESH_HANDSHAKE"' in str(raw)
        assert '"3.1"' in str(raw)


async def test_run_skill_start_mission_controls_and_artifact_await() -> None:
    token = generate_mesh_token()
    safety_events: list[RemoteSafetyEvent] = []

    async with MockDroidPilotServer(token=token, step_delay_s=0.02) as server:
        client = DroidPilotBridgeClient(
            host="127.0.0.1",
            port=server.port,
            token=token,
            on_safety_event=lambda ev: _append_async(safety_events, ev),
        )
        try:
            await client.connect(auto_ping=True)

            # 1. RUN_SKILL exact contract -> COMMAND_ACK -> MESH_ARTIFACT
            corr_skill = "corr-skill-42"
            ack = await client.run_skill(
                42,
                "compare_marketplace_prices",
                {"query": "SSD NVMe 1TB", "budget": "1600000"},
                correlation_id=corr_skill,
            )
            assert ack.accepted is True
            assert ack.command == "RUN_SKILL"

            artifact = await client.await_mesh_artifact(corr_skill, timeout_s=5.0)
            assert artifact.correlation_id == corr_skill
            assert artifact.source_device == "android"
            assert artifact.mode == DroidPilotArtifactMode.SKILL_REPLAY
            assert artifact.status == DroidPilotArtifactStatus.SUCCESS
            parsed = artifact.parsed_payload()
            assert parsed["skillId"] == 42
            assert "topPick" in parsed

            # 2. START_MISSION RESEARCH_COMPARE + PAUSE / RESUME controls
            corr_mission = "corr-research-01"
            ack2 = await client.start_mission(
                "Compare SSD NVMe 1TB deals on Android",
                DroidPilotRunMode.RESEARCH_COMPARE,
                correlation_id=corr_mission,
            )
            assert ack2.accepted is True
            pause_ack = await client.pause_remote(correlation_id=corr_mission, wait_for_ack=True)
            assert pause_ack is not None and pause_ack.command == "PAUSE"
            resume_ack = await client.resume_remote(correlation_id=corr_mission, wait_for_ack=True)
            assert resume_ack is not None and resume_ack.command == "RESUME"

            artifact2 = await client.await_mesh_artifact(corr_mission, timeout_s=5.0)
            assert artifact2.mode == DroidPilotArtifactMode.RESEARCH_COMPARE
            assert artifact2.status == DroidPilotArtifactStatus.SUCCESS
            assert "Samsung 990 PRO" in artifact2.parsed_payload().get("topPick", "")
            assert safety_events == []
        finally:
            await client.disconnect()


async def test_setup_adb_forward_handles_missing_adb_no_device_and_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. adb not found
    monkeypatch.setattr(
        "ghost_os.bridge.droidpilot_bridge._find_adb_executable",
        lambda _p=None: None,
    )
    missing = await setup_adb_forward(port=8765)
    assert missing.ok is False
    assert missing.error_code == "adb_not_found"
    assert missing.command == "adb forward tcp:8765 tcp:8765"

    # 2. Invalid serial rejected against injection
    with pytest.raises(ValueError, match="Invalid ADB"):
        await setup_adb_forward(port=8765, serial="emulator-5554; whoami")

    # 3. Mocked subprocess returning no devices/emulators found
    class _FakeProc:
        def __init__(self, returncode: int, stdout: bytes, stderr: bytes) -> None:
            self.returncode = returncode
            self._stdout = stdout
            self._stderr = stderr

        async def communicate(self) -> tuple[bytes, bytes]:
            return self._stdout, self._stderr

        def kill(self) -> None:
            pass

    monkeypatch.setattr(
        "ghost_os.bridge.droidpilot_bridge._find_adb_executable",
        lambda _p=None: "/usr/bin/adb",
    )

    async def _fake_no_device(*_args: Any, **_kwargs: Any) -> _FakeProc:
        return _FakeProc(1, b"", b"adb: error: no devices/emulators found\n")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_no_device)
    no_dev = await setup_adb_forward(port=8765)
    assert no_dev.ok is False
    assert no_dev.error_code == "no_device_connected"

    # 4. Mocked subprocess succeeding
    captured_argv: list[str] = []

    async def _fake_ok(*args: Any, **_kwargs: Any) -> _FakeProc:
        captured_argv.extend(str(a) for a in args)
        return _FakeProc(0, b"8765\n", b"")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_ok)
    ok_res = await setup_adb_forward(port=8765)
    assert ok_res.ok is True
    assert ok_res.port == 8765
    assert ok_res.remote_port == 8765
    assert captured_argv == ["/usr/bin/adb", "forward", "tcp:8765", "tcp:8765"]


async def _append_async(bucket: list[RemoteSafetyEvent], item: RemoteSafetyEvent) -> None:
    bucket.append(item)
