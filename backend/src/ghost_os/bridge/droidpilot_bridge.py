"""Cross-device WebSocket protocol schema & router for GhostOS <-> DroidPilot Android."""

from __future__ import annotations

import hmac
from collections import deque
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter, field_validator

from ghost_os.schemas import AgentMode, AgentPhase, Rect, new_id, utc_now_iso

BRIDGE_PROTOCOL_VERSION = "1.0.0"


class DevicePlatform(StrEnum):
    WINDOWS = "windows"
    ANDROID = "android"


class DeviceCapability(StrEnum):
    UIA_OBSERVE = "uia_observe"
    ACCESSIBILITY_TREE = "accessibility_tree"
    VISION_CAPTURE = "vision_capture"
    AUTO_ACT = "auto_act"
    COPILOT_AR = "copilot_ar"
    APP_LAUNCH = "app_launch"
    CLIPBOARD_SYNC = "clipboard_sync"
    NOTIFICATION_READ = "notification_read"
    SAFETY_GATE = "safety_gate"


class BridgeSubTaskStatus(StrEnum):
    QUEUED = "queued"
    ACCEPTED = "accepted"
    RUNNING = "running"
    SAFETY_PAUSE = "safety_pause"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class DeviceInfo(BaseModel):
    """Registered peer descriptor on the GhostOS <-> DroidPilot bridge."""

    device_id: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._\-:]+$")
    display_name: str = Field(min_length=1, max_length=80)
    platform: DevicePlatform
    os_version: str = Field(default="", max_length=64)
    app_version: str = Field(default="1.0.0", max_length=32)
    capabilities: list[DeviceCapability] = Field(default_factory=list)
    connected_at: str = Field(default_factory=utc_now_iso)
    last_seen_at: str = Field(default_factory=utc_now_iso)
    battery_pct: int | None = Field(default=None, ge=0, le=100)


class _BaseBridgeMessage(BaseModel):
    protocol_version: str = Field(default=BRIDGE_PROTOCOL_VERSION, pattern=r"^\d+\.\d+\.\d+$")
    message_id: str = Field(default_factory=lambda: new_id("msg"), min_length=6, max_length=64)
    timestamp: str = Field(default_factory=utc_now_iso)


class BridgeHandshakeMessage(_BaseBridgeMessage):
    type: Literal["bridge_handshake"] = "bridge_handshake"
    device: DeviceInfo
    auth_token: str | None = Field(default=None, max_length=256)


class BridgeHandshakeAckMessage(_BaseBridgeMessage):
    type: Literal["bridge_handshake_ack"] = "bridge_handshake_ack"
    accepted: bool
    session_id: str | None = None
    host_device_id: str = "ghostos-win-primary"
    reason: str = ""
    peer_devices: list[DeviceInfo] = Field(default_factory=list)


class BridgeHeartbeatMessage(_BaseBridgeMessage):
    type: Literal["bridge_heartbeat"] = "bridge_heartbeat"
    device_id: str = Field(min_length=3, max_length=64)
    battery_pct: int | None = Field(default=None, ge=0, le=100)
    active_task_id: str | None = Field(default=None, max_length=64)


class SubTaskDispatchMessage(_BaseBridgeMessage):
    """Dispatch a cross-device sub-task (Windows -> Android or Android -> Windows)."""

    type: Literal["sub_task_dispatch"] = "sub_task_dispatch"
    task_id: str = Field(default_factory=lambda: new_id("btask"), min_length=6, max_length=64)
    correlation_id: str = Field(default_factory=lambda: new_id("corr"), min_length=4, max_length=64)
    source_device_id: str = Field(min_length=3, max_length=64)
    target_device_id: str = Field(min_length=3, max_length=64)
    goal: str = Field(min_length=1, max_length=1500)
    mode: AgentMode = AgentMode.AUTO_ACT
    target_app_or_package: str | None = Field(default=None, max_length=180)
    context_payload: dict[str, Any] = Field(default_factory=dict)
    require_safety_gate: bool = True
    timeout_seconds: int = Field(default=90, ge=5, le=600)
    priority: Literal["low", "normal", "high"] = "normal"

    @field_validator("goal")
    @classmethod
    def _clean_goal(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Sub-task goal must not be empty.")
        return cleaned


class SubTaskProgressMessage(_BaseBridgeMessage):
    type: Literal["sub_task_progress"] = "sub_task_progress"
    task_id: str = Field(min_length=6, max_length=64)
    device_id: str = Field(min_length=3, max_length=64)
    status: BridgeSubTaskStatus
    phase: AgentPhase = AgentPhase.OBSERVING
    step: int = Field(default=0, ge=0, le=100)
    progress_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    status_text: str = Field(default="", max_length=280)
    target_rect: Rect | None = None


class SubTaskResultMessage(_BaseBridgeMessage):
    type: Literal["sub_task_result"] = "sub_task_result"
    task_id: str = Field(min_length=6, max_length=64)
    correlation_id: str = Field(default="", max_length=64)
    device_id: str = Field(min_length=3, max_length=64)
    status: Literal["completed", "failed", "cancelled", "rejected"]
    summary: str = Field(default="", max_length=1500)
    output_data: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = Field(default=None, max_length=64)
    duration_ms: float = Field(default=0.0, ge=0.0)
    tokens_used: int = Field(default=0, ge=0)


class SubTaskCancelMessage(_BaseBridgeMessage):
    type: Literal["sub_task_cancel"] = "sub_task_cancel"
    task_id: str = Field(min_length=6, max_length=64)
    requested_by: str = Field(min_length=3, max_length=64)
    reason: str = Field(default="user_cancelled", max_length=160)


class ContextHandoffMessage(_BaseBridgeMessage):
    """Lightweight handoff of URL, intent, or safe text snippet between PC and Android."""

    type: Literal["context_handoff"] = "context_handoff"
    source_device_id: str = Field(min_length=3, max_length=64)
    target_device_id: str = Field(min_length=3, max_length=64)
    kind: Literal["url", "text_snippet", "file_metadata", "deep_link"]
    payload: dict[str, Any] = Field(default_factory=dict)
    contains_sensitive_data: bool = False


class BridgeErrorMessage(_BaseBridgeMessage):
    type: Literal["bridge_error"] = "bridge_error"
    code: str = Field(min_length=2, max_length=64)
    message: str = Field(min_length=1, max_length=400)
    ref_message_id: str | None = None


BridgeEnvelope = Annotated[
    BridgeHandshakeMessage
    | BridgeHandshakeAckMessage
    | BridgeHeartbeatMessage
    | SubTaskDispatchMessage
    | SubTaskProgressMessage
    | SubTaskResultMessage
    | SubTaskCancelMessage
    | ContextHandoffMessage
    | BridgeErrorMessage,
    Field(discriminator="type"),
]

_BRIDGE_ADAPTER: TypeAdapter[BridgeEnvelope] = TypeAdapter(BridgeEnvelope)


def parse_bridge_message(raw: dict[str, Any] | str | bytes) -> BridgeEnvelope:
    """Strictly validate an incoming raw JSON string/bytes/dict against BridgeEnvelope."""
    if isinstance(raw, (str, bytes)):
        return _BRIDGE_ADAPTER.validate_json(raw)
    return _BRIDGE_ADAPTER.validate_python(raw)


class SubTaskRecord(BaseModel):
    """In-memory tracking entry for an active or completed cross-device sub-task."""

    task_id: str
    correlation_id: str
    source_device_id: str
    target_device_id: str
    goal: str
    mode: AgentMode
    status: BridgeSubTaskStatus = BridgeSubTaskStatus.QUEUED
    phase: AgentPhase = AgentPhase.IDLE
    step: int = 0
    progress_ratio: float = 0.0
    status_text: str = "Queued"
    result: SubTaskResultMessage | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class DroidPilotBridgeRouter:
    """Protocol state machine managing paired devices, replay defense, and sub-task routing."""

    def __init__(
        self,
        *,
        host_device_id: str = "ghostos-win-primary",
        shared_token: str | None = None,
        max_replay_cache: int = 2048,
    ) -> None:
        self.host_device_id = host_device_id
        self._shared_token = (shared_token or "").strip() or None
        self._devices: dict[str, DeviceInfo] = {}
        self._tasks: dict[str, SubTaskRecord] = {}
        self._seen_order: deque[str] = deque(maxlen=max_replay_cache)
        self._seen_set: set[str] = set()

    @property
    def connected_devices(self) -> list[DeviceInfo]:
        return list(self._devices.values())

    def get_task(self, task_id: str) -> SubTaskRecord | None:
        return self._tasks.get(task_id)

    def list_tasks(self) -> list[SubTaskRecord]:
        return list(self._tasks.values())

    def _record_message_id(self, message_id: str) -> bool:
        """Return False if message_id was already seen (replay protection)."""
        if message_id in self._seen_set:
            return False
        if len(self._seen_order) == self._seen_order.maxlen:
            evicted = self._seen_order.popleft()
            self._seen_set.discard(evicted)
        self._seen_order.append(message_id)
        self._seen_set.add(message_id)
        return True

    def _check_major_version(self, version: str) -> bool:
        expected_major = BRIDGE_PROTOCOL_VERSION.split(".", 1)[0]
        got_major = version.split(".", 1)[0]
        return expected_major == got_major

    def unregister_device(self, device_id: str) -> None:
        self._devices.pop(device_id, None)

    def handle_message(self, message: BridgeEnvelope) -> BridgeEnvelope | None:
        """Process a validated bridge frame and return an immediate response frame if needed."""
        if not self._check_major_version(message.protocol_version):
            return BridgeErrorMessage(
                code="incompatible_protocol_version",
                message=(
                    f"Unsupported protocol version '{message.protocol_version}'; "
                    f"expected major {BRIDGE_PROTOCOL_VERSION.split('.')[0]}.x."
                ),
                ref_message_id=message.message_id,
            )

        if not self._record_message_id(message.message_id):
            return BridgeErrorMessage(
                code="duplicate_message_id",
                message=f"Replay detected for message_id '{message.message_id}'.",
                ref_message_id=message.message_id,
            )

        match message:
            case BridgeHandshakeMessage():
                return self._handle_handshake(message)
            case BridgeHeartbeatMessage():
                return self._handle_heartbeat(message)
            case SubTaskDispatchMessage():
                return self._handle_dispatch(message)
            case SubTaskProgressMessage():
                return self._handle_progress(message)
            case SubTaskResultMessage():
                return self._handle_result(message)
            case SubTaskCancelMessage():
                return self._handle_cancel(message)
            case ContextHandoffMessage():
                if message.contains_sensitive_data:
                    return BridgeErrorMessage(
                        code="sensitive_handoff_blocked",
                        message=(
                            "Cross-device handoff of sensitive data requires "
                            "explicit user approval."
                        ),
                        ref_message_id=message.message_id,
                    )
                if (
                    message.target_device_id != self.host_device_id
                    and message.target_device_id not in self._devices
                ):
                    return BridgeErrorMessage(
                        code="target_device_offline",
                        message=f"Target device '{message.target_device_id}' is not connected.",
                        ref_message_id=message.message_id,
                    )
                return None
            case _:
                return None

    def _handle_handshake(self, msg: BridgeHandshakeMessage) -> BridgeHandshakeAckMessage:
        if self._shared_token is not None:
            candidate = (msg.auth_token or "").strip()
            if not candidate or not hmac.compare_digest(candidate, self._shared_token):
                return BridgeHandshakeAckMessage(
                    accepted=False,
                    host_device_id=self.host_device_id,
                    reason="invalid_shared_token",
                )

        now = utc_now_iso()
        info = msg.device.model_copy(update={"connected_at": now, "last_seen_at": now})
        self._devices[info.device_id] = info
        return BridgeHandshakeAckMessage(
            accepted=True,
            session_id=new_id("bsess"),
            host_device_id=self.host_device_id,
            reason="paired",
            peer_devices=list(self._devices.values()),
        )

    def _handle_heartbeat(self, msg: BridgeHeartbeatMessage) -> BridgeErrorMessage | None:
        existing = self._devices.get(msg.device_id)
        if existing is None:
            return BridgeErrorMessage(
                code="device_not_registered",
                message=f"Device '{msg.device_id}' must complete bridge_handshake first.",
                ref_message_id=msg.message_id,
            )
        self._devices[msg.device_id] = existing.model_copy(
            update={
                "last_seen_at": utc_now_iso(),
                "battery_pct": msg.battery_pct
                if msg.battery_pct is not None
                else existing.battery_pct,
            }
        )
        return None

    def _handle_dispatch(self, msg: SubTaskDispatchMessage) -> BridgeEnvelope:
        if (
            msg.target_device_id != self.host_device_id
            and msg.target_device_id not in self._devices
        ):
            return BridgeErrorMessage(
                code="target_device_offline",
                message=f"Target device '{msg.target_device_id}' is not connected.",
                ref_message_id=msg.message_id,
            )

        record = SubTaskRecord(
            task_id=msg.task_id,
            correlation_id=msg.correlation_id,
            source_device_id=msg.source_device_id,
            target_device_id=msg.target_device_id,
            goal=msg.goal,
            mode=msg.mode,
            status=BridgeSubTaskStatus.ACCEPTED,
            status_text=f"Accepted for {msg.target_device_id}",
        )
        self._tasks[msg.task_id] = record
        return SubTaskProgressMessage(
            task_id=msg.task_id,
            device_id=msg.target_device_id,
            status=BridgeSubTaskStatus.ACCEPTED,
            phase=AgentPhase.OBSERVING,
            step=0,
            progress_ratio=0.0,
            status_text="Sub-task accepted by bridge router.",
        )

    def _handle_progress(self, msg: SubTaskProgressMessage) -> BridgeErrorMessage | None:
        record = self._tasks.get(msg.task_id)
        if record is None:
            return BridgeErrorMessage(
                code="unknown_task_id",
                message=f"No tracked sub-task found for '{msg.task_id}'.",
                ref_message_id=msg.message_id,
            )
        record.status = msg.status
        record.phase = msg.phase
        record.step = msg.step
        record.progress_ratio = msg.progress_ratio
        record.status_text = msg.status_text
        record.updated_at = utc_now_iso()
        return None

    def _handle_result(self, msg: SubTaskResultMessage) -> BridgeErrorMessage | None:
        record = self._tasks.get(msg.task_id)
        if record is None:
            return BridgeErrorMessage(
                code="unknown_task_id",
                message=f"No tracked sub-task found for '{msg.task_id}'.",
                ref_message_id=msg.message_id,
            )
        record.status = BridgeSubTaskStatus(msg.status)
        record.progress_ratio = 1.0 if msg.status == "completed" else record.progress_ratio
        record.status_text = msg.summary or msg.status
        record.result = msg
        record.updated_at = utc_now_iso()
        return None

    def _handle_cancel(self, msg: SubTaskCancelMessage) -> BridgeEnvelope:
        record = self._tasks.get(msg.task_id)
        if record is None:
            return BridgeErrorMessage(
                code="unknown_task_id",
                message=f"No tracked sub-task found for '{msg.task_id}'.",
                ref_message_id=msg.message_id,
            )
        record.status = BridgeSubTaskStatus.CANCELLED
        record.status_text = f"Cancelled: {msg.reason}"
        record.updated_at = utc_now_iso()
        return SubTaskResultMessage(
            task_id=msg.task_id,
            correlation_id=record.correlation_id,
            device_id=record.target_device_id,
            status="cancelled",
            summary=f"Cancelled by {msg.requested_by}: {msg.reason}",
        )
