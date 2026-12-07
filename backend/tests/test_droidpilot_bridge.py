"""Unit tests for DroidPilot cross-device WebSocket bridge protocol & router."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from ghost_os.bridge.droidpilot_bridge import (
    BridgeErrorMessage,
    BridgeHandshakeAckMessage,
    BridgeHandshakeMessage,
    BridgeHeartbeatMessage,
    BridgeSubTaskStatus,
    ContextHandoffMessage,
    DeviceCapability,
    DeviceInfo,
    DevicePlatform,
    DroidPilotBridgeRouter,
    SubTaskCancelMessage,
    SubTaskDispatchMessage,
    SubTaskProgressMessage,
    SubTaskResultMessage,
    parse_bridge_message,
)
from ghost_os.schemas import AgentMode, AgentPhase, Rect


def _android_device(device_id: str = "droidpilot-pixel9-01") -> DeviceInfo:
    return DeviceInfo(
        device_id=device_id,
        display_name="Pixel 9 Pro (DroidPilot)",
        platform=DevicePlatform.ANDROID,
        os_version="Android 15",
        capabilities=[
            DeviceCapability.ACCESSIBILITY_TREE,
            DeviceCapability.AUTO_ACT,
            DeviceCapability.COPILOT_AR,
            DeviceCapability.SAFETY_GATE,
        ],
        battery_pct=84,
    )


def test_bridge_handshake_auth_and_device_registration() -> None:
    router = DroidPilotBridgeRouter(shared_token="pair-secret-2026")

    bad_ack = router.handle_message(
        BridgeHandshakeMessage(device=_android_device(), auth_token="wrong-token")
    )
    assert isinstance(bad_ack, BridgeHandshakeAckMessage)
    assert bad_ack.accepted is False
    assert bad_ack.reason == "invalid_shared_token"
    assert router.connected_devices == []

    good_ack = router.handle_message(
        BridgeHandshakeMessage(device=_android_device(), auth_token="pair-secret-2026")
    )
    assert isinstance(good_ack, BridgeHandshakeAckMessage)
    assert good_ack.accepted is True
    assert good_ack.session_id is not None
    assert len(router.connected_devices) == 1


def test_bridge_subtask_full_lifecycle_and_cancellation() -> None:
    router = DroidPilotBridgeRouter()
    android = _android_device()
    router.handle_message(BridgeHandshakeMessage(device=android))

    dispatch = SubTaskDispatchMessage(
        source_device_id=router.host_device_id,
        target_device_id=android.device_id,
        goal="Open WhatsApp and locate shipping update from courier",
        mode=AgentMode.COPILOT_AR,
        target_app_or_package="com.whatsapp",
        require_safety_gate=True,
    )
    raw_json = dispatch.model_dump_json()
    parsed = parse_bridge_message(raw_json)
    assert isinstance(parsed, SubTaskDispatchMessage)

    ack = router.handle_message(parsed)
    assert isinstance(ack, SubTaskProgressMessage)
    assert ack.status == BridgeSubTaskStatus.ACCEPTED

    err = router.handle_message(
        SubTaskProgressMessage(
            task_id=dispatch.task_id,
            device_id=android.device_id,
            status=BridgeSubTaskStatus.RUNNING,
            phase=AgentPhase.GUIDING,
            step=2,
            progress_ratio=0.6,
            status_text="Highlighting courier thread",
            target_rect=Rect(left=24, top=320, right=1056, bottom=460),
        )
    )
    assert err is None
    record = router.get_task(dispatch.task_id)
    assert record is not None
    assert record.status == BridgeSubTaskStatus.RUNNING
    assert record.progress_ratio == 0.6

    res_err = router.handle_message(
        SubTaskResultMessage(
            task_id=dispatch.task_id,
            correlation_id=dispatch.correlation_id,
            device_id=android.device_id,
            status="completed",
            summary="Tracking code extracted.",
            output_data={"tracking_code": "GH-2026-8812"},
            duration_ms=1420.5,
            tokens_used=0,
        )
    )
    assert res_err is None
    assert record.status == BridgeSubTaskStatus.COMPLETED
    assert record.result is not None
    assert record.result.output_data["tracking_code"] == "GH-2026-8812"

    # Cancellation flow on a second task
    dispatch2 = SubTaskDispatchMessage(
        source_device_id=router.host_device_id,
        target_device_id=android.device_id,
        goal="Open Settings",
    )
    router.handle_message(dispatch2)
    cancelled = router.handle_message(
        SubTaskCancelMessage(
            task_id=dispatch2.task_id,
            requested_by=router.host_device_id,
            reason="user_pressed_esc",
        )
    )
    assert isinstance(cancelled, SubTaskResultMessage)
    assert cancelled.status == "cancelled"


def test_bridge_replay_protection_version_check_and_sensitive_handoff_block() -> None:
    router = DroidPilotBridgeRouter()
    android = _android_device()
    router.handle_message(BridgeHandshakeMessage(device=android))

    hb = BridgeHeartbeatMessage(device_id=android.device_id, battery_pct=79)
    assert router.handle_message(hb) is None
    # Replay same message_id must be rejected
    replay = router.handle_message(hb)
    assert isinstance(replay, BridgeErrorMessage)
    assert replay.code == "duplicate_message_id"

    # Incompatible protocol major version
    bad_ver = BridgeHeartbeatMessage(
        protocol_version="2.0.0",
        device_id=android.device_id,
    )
    ver_err = router.handle_message(bad_ver)
    assert isinstance(ver_err, BridgeErrorMessage)
    assert ver_err.code == "incompatible_protocol_version"

    # Sensitive context handoff blocked
    handoff_err = router.handle_message(
        ContextHandoffMessage(
            source_device_id=router.host_device_id,
            target_device_id=android.device_id,
            kind="text_snippet",
            payload={"text": "OTP 123456"},
            contains_sensitive_data=True,
        )
    )
    assert isinstance(handoff_err, BridgeErrorMessage)
    assert handoff_err.code == "sensitive_handoff_blocked"

    # Offline target rejected
    offline = router.handle_message(
        SubTaskDispatchMessage(
            source_device_id=router.host_device_id,
            target_device_id="missing-device",
            goal="Ping",
        )
    )
    assert isinstance(offline, BridgeErrorMessage)
    assert offline.code == "target_device_offline"


def test_bridge_schema_rejects_malformed_frames() -> None:
    with pytest.raises(ValidationError):
        parse_bridge_message({"type": "unknown_type"})

    with pytest.raises(ValidationError):
        parse_bridge_message(
            {
                "type": "sub_task_dispatch",
                "source_device_id": "win-1",
                "target_device_id": "and-1",
                "goal": "   ",
            }
        )
