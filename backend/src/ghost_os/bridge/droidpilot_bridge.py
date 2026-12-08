"""Cross-device WebSocket protocol schema, router, and live DroidPilot v3.1 client."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import subprocess  # nosec B404 - strictly shell=False for adb forward
import sys
import time
from collections import deque
from collections.abc import Awaitable, Callable
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import parse_qs, quote, urlparse

from pydantic import BaseModel, ConfigDict, Field, SecretStr, TypeAdapter, field_validator
from websockets.asyncio.client import ClientConnection
from websockets.asyncio.client import connect as ws_connect
from websockets.asyncio.server import Server as WsServer
from websockets.asyncio.server import ServerConnection
from websockets.asyncio.server import serve as ws_serve
from websockets.exceptions import ConnectionClosed, InvalidHandshake, WebSocketException

from ghost_os.config import validate_loopback_host
from ghost_os.logging_utils import redact_secrets, register_runtime_secret
from ghost_os.schemas import AgentMode, AgentPhase, Rect, new_id, utc_now_iso

logger = logging.getLogger(__name__)

BRIDGE_PROTOCOL_VERSION = "1.0.0"
MESH_PROTOCOL_VERSION = "3.1"
DEFAULT_DROIDPILOT_PORT = 8765
DROIDPILOT_TOKEN_HEADER = "X-DroidPilot-Token"
_ADB_SERIAL_RE = re.compile(r"^[a-zA-Z0-9._:\-]+$")


# ==============================================================================
# GhostOS v1/v2 Inbound Bridge Router Protocol (`/ws/bridge`) — Non-Breaking
# ==============================================================================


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


# ==============================================================================
# DroidPilot Cross-Device Mesh Protocol v3.1 (Exact Wire Contract)
# ==============================================================================


class DroidPilotRunMode(StrEnum):
    """Execution runMode accepted by DroidPilot v3.1 START_MISSION."""

    AUTO_ACT = "AUTO_ACT"
    COPILOT_GUIDE = "COPILOT_GUIDE"
    RESEARCH_COMPARE = "RESEARCH_COMPARE"


class DroidPilotArtifactMode(StrEnum):
    """Execution mode reported in DroidPilot v3.1 MESH_ARTIFACT."""

    SKILL_REPLAY = "SKILL_REPLAY"
    AUTO_ACT = "AUTO_ACT"
    COPILOT_GUIDE = "COPILOT_GUIDE"
    RESEARCH_COMPARE = "RESEARCH_COMPARE"


class DroidPilotArtifactStatus(StrEnum):
    """Terminal status reported in DroidPilot v3.1 MESH_ARTIFACT."""

    SUCCESS = "SUCCESS"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class DroidPilotSkillSpec(BaseModel):
    """Single skill descriptor published in MESH_HANDSHAKE.availableSkills."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: int = Field(ge=0)
    name: str = Field(min_length=1, max_length=160)
    parameter_keys: list[str] = Field(default_factory=list, alias="parameterKeys")
    description: str = Field(default="", max_length=320)


class MeshHandshakeInfo(BaseModel):
    """Nested `meshHandshake` payload inside DroidPilot v3.1 MESH_HANDSHAKE."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    device: str = "android"
    device_model: str = Field(default="", alias="deviceModel")
    app_version: str = Field(default="3.0.0", alias="appVersion")
    protocol_version: str = Field(default=MESH_PROTOCOL_VERSION, alias="protocolVersion")
    accessibility_ready: bool = Field(default=False, alias="accessibilityReady")
    guardian_enabled: bool = Field(default=True, alias="guardianEnabled")
    available_skills: list[DroidPilotSkillSpec] = Field(
        default_factory=list, alias="availableSkills"
    )

    @property
    def display_device_model(self) -> str:
        if self.device_model.strip():
            return self.device_model.strip()
        if self.device.strip().lower() == "android":
            return "Android Device"
        return self.device.strip() or "Android Device"


class MeshHandshakeFrame(BaseModel):
    """Exact DroidPilot v3.1 MESH_HANDSHAKE frame."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    type: Literal["MESH_HANDSHAKE"] = "MESH_HANDSHAKE"
    accepted: bool = True
    protocol_version: str = Field(default=MESH_PROTOCOL_VERSION, alias="protocolVersion")
    correlation_id: str = Field(default="", alias="correlationId")
    request_id: str = Field(default="", alias="requestId")
    mesh_handshake: MeshHandshakeInfo = Field(alias="meshHandshake")


class CommandAckFrame(BaseModel):
    """DroidPilot v3.1 COMMAND_ACK response frame."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    type: Literal["COMMAND_ACK"] = "COMMAND_ACK"
    accepted: bool = True
    command: str = ""
    request_id: str = Field(default="", alias="requestId")
    correlation_id: str = Field(default="", alias="correlationId")
    message: str = ""


class MeshArtifactPayload(BaseModel):
    """Nested `meshArtifact` payload emitted when an Android skill or mission completes."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    correlation_id: str = Field(default="", alias="correlationId")
    source_device: str = Field(default="android", alias="sourceDevice")
    mode: DroidPilotArtifactMode = DroidPilotArtifactMode.AUTO_ACT
    status: DroidPilotArtifactStatus = DroidPilotArtifactStatus.SUCCESS
    summary: str = ""
    structured_payload_json: str = Field(default="{}", alias="structuredPayloadJson")
    timestamp_ms: int = Field(
        default_factory=lambda: int(time.time() * 1000), alias="timestampMs"
    )

    def parsed_payload(self) -> dict[str, Any]:
        """Safely decode `structuredPayloadJson` into a dictionary."""
        raw = (self.structured_payload_json or "").strip()
        if not raw:
            return {}
        try:
            decoded = json.loads(raw)
        except json.JSONDecodeError:
            return {"raw": raw}
        if isinstance(decoded, dict):
            return decoded
        return {"value": decoded}


class MeshArtifactFrame(BaseModel):
    """Exact DroidPilot v3.1 MESH_ARTIFACT frame."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    type: Literal["MESH_ARTIFACT"] = "MESH_ARTIFACT"
    correlation_id: str = Field(default="", alias="correlationId")
    protocol_version: str = Field(default=MESH_PROTOCOL_VERSION, alias="protocolVersion")
    mesh_artifact: MeshArtifactPayload = Field(alias="meshArtifact")


class RemoteSafetyEvent(BaseModel):
    """Normalized safety/guardian pause event mirrored from DroidPilot to GhostOS HUD."""

    event_type: Literal["SAFETY_PAUSE", "GUARDIAN_ALERT"] = "SAFETY_PAUSE"
    correlation_id: str = ""
    confirmation_id: str = ""
    risk_level: str = "HIGH"
    title: str = "Android Safety Gate"
    reason: str = ""
    action_summary: str = ""
    package_name: str = ""
    target_label: str = ""
    requires_approval: bool = True
    timestamp: str = Field(default_factory=utc_now_iso)


class AdbForwardResult(BaseModel):
    """Diagnostic outcome returned by `setup_adb_forward`."""

    ok: bool
    port: int
    remote_port: int
    command: str
    stdout: str = ""
    stderr: str = ""
    error_code: str | None = None
    message: str = ""


def generate_mesh_token() -> str:
    """Generate a cryptographically secure 192-bit (24-byte) URL-safe pairing token."""
    token = secrets.token_urlsafe(24)
    register_runtime_secret(token)
    return token


def format_safe_endpoint(host: str, port: int) -> str:
    """Format a loopback WebSocket endpoint without query parameters or tokens."""
    if ":" in host and not host.startswith("["):
        return f"ws://[{host}]:{port}"
    return f"ws://{host}:{port}"


def sanitize_ws_url(url: str) -> str:
    """Return a log-safe `ws://host:port` string guaranteed never to include `?token=...`."""
    parsed = urlparse(url)
    host = parsed.hostname or "unknown"
    port = parsed.port
    scheme = parsed.scheme or "ws"
    if port is not None:
        return f"{scheme}://{host}:{port}"
    return f"{scheme}://{host}"


def validate_droidpilot_endpoint(
    *,
    host: str = "127.0.0.1",
    port: int = DEFAULT_DROIDPILOT_PORT,
    url: str | None = None,
) -> tuple[str, int]:
    """Strictly validate that DroidPilot endpoints target loopback (`127.0.0.1`/`localhost`/`::1`).

    Refuses non-loopback hosts, LAN IPs, external domains, and non-`ws` schemes.
    """
    resolved_host = host
    resolved_port = port

    if url is not None:
        raw_url = url.strip()
        parsed = urlparse(raw_url)
        if parsed.scheme.lower() != "ws":
            raise ValueError(
                f"Refusing DroidPilot scheme '{parsed.scheme or 'empty'}'. "
                "Only loopback 'ws://' endpoints are permitted."
            )
        if not parsed.hostname:
            raise ValueError("DroidPilot WebSocket URL must specify a loopback host.")
        resolved_host = parsed.hostname
        if parsed.port is not None:
            resolved_port = parsed.port

    validated_host = validate_loopback_host(resolved_host)
    if not isinstance(resolved_port, int) or not (1 <= resolved_port <= 65535):
        raise ValueError(f"Invalid DroidPilot port '{resolved_port}'. Expected 1..65535.")
    return validated_host, resolved_port


def _find_adb_executable(explicit_path: str | None = None) -> str | None:
    """Locate `adb` across PATH and standard Windows/Linux Android SDK folders."""
    if explicit_path:
        candidate = Path(explicit_path)
        if candidate.is_file():
            return str(candidate)
        found_explicit = shutil.which(explicit_path)
        if found_explicit:
            return found_explicit
        return None

    found = shutil.which("adb")
    if found:
        return found

    if sys.platform == "win32":
        exe_name = "adb.exe"
        roots = [
            os.environ.get("ANDROID_HOME", ""),
            os.environ.get("ANDROID_SDK_ROOT", ""),
            str(Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk")
            if os.environ.get("LOCALAPPDATA")
            else "",
        ]
    else:
        exe_name = "adb"
        roots = [
            os.environ.get("ANDROID_HOME", ""),
            os.environ.get("ANDROID_SDK_ROOT", ""),
            str(Path.home() / "Android" / "Sdk"),
        ]

    for root in roots:
        if not root:
            continue
        candidate = Path(root) / "platform-tools" / exe_name
        if candidate.is_file():
            return str(candidate)
    return None


async def setup_adb_forward(
    port: int = DEFAULT_DROIDPILOT_PORT,
    *,
    remote_port: int | None = None,
    serial: str | None = None,
    adb_path: str | None = None,
    timeout_s: float = 8.0,
) -> AdbForwardResult:
    """Run `adb forward tcp:<port> tcp:<remote_port>` safely on Windows and Ubuntu.

    Never uses `shell=True`. Returns structured diagnostics if `adb` is missing,
    no emulator/device is attached, or forwarding fails.
    """
    target_remote = port if remote_port is None else remote_port
    if not isinstance(port, int) or not (1024 <= port <= 65535):
        raise ValueError(f"Local port must be between 1024 and 65535 (got {port}).")
    if not isinstance(target_remote, int) or not (1024 <= target_remote <= 65535):
        raise ValueError(f"Remote port must be between 1024 and 65535 (got {target_remote}).")

    cleaned_serial: str | None = None
    if serial is not None and serial.strip():
        cleaned_serial = serial.strip()
        if not _ADB_SERIAL_RE.match(cleaned_serial):
            raise ValueError(f"Invalid ADB device serial '{serial}'.")

    cmd_preview = f"adb forward tcp:{port} tcp:{target_remote}"
    if cleaned_serial:
        cmd_preview = f"adb -s {cleaned_serial} forward tcp:{port} tcp:{target_remote}"

    resolved_adb = _find_adb_executable(adb_path)
    if resolved_adb is None:
        return AdbForwardResult(
            ok=False,
            port=port,
            remote_port=target_remote,
            command=cmd_preview,
            error_code="adb_not_found",
            message=(
                "Android `adb` executable not found in PATH or Android SDK platform-tools. "
                "Install Android Platform-Tools or use Mesh Simulation Mode."
            ),
        )

    argv: list[str] = [resolved_adb]
    if cleaned_serial:
        argv.extend(["-s", cleaned_serial])
    argv.extend(["forward", f"tcp:{port}", f"tcp:{target_remote}"])

    proc_kwargs: dict[str, Any] = {
        "stdout": asyncio.subprocess.PIPE,
        "stderr": asyncio.subprocess.PIPE,
    }
    if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        proc_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    try:
        proc = await asyncio.create_subprocess_exec(*argv, **proc_kwargs)
    except FileNotFoundError:
        return AdbForwardResult(
            ok=False,
            port=port,
            remote_port=target_remote,
            command=cmd_preview,
            error_code="adb_not_found",
            message="Android `adb` executable could not be launched.",
        )
    except OSError as exc:
        return AdbForwardResult(
            ok=False,
            port=port,
            remote_port=target_remote,
            command=cmd_preview,
            error_code="adb_os_error",
            message=f"Failed to spawn adb: {exc}",
        )

    try:
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(Exception):
            await proc.communicate()
        return AdbForwardResult(
            ok=False,
            port=port,
            remote_port=target_remote,
            command=cmd_preview,
            error_code="adb_timeout",
            message=f"Timed out waiting for `{cmd_preview}` ({timeout_s:.1f}s).",
        )

    stdout = stdout_b.decode("utf-8", errors="replace").strip()
    stderr = stderr_b.decode("utf-8", errors="replace").strip()
    combined = f"{stdout}\n{stderr}".lower()

    if proc.returncode == 0:
        logger.info("Configured ADB loopback tunnel: %s", cmd_preview)
        return AdbForwardResult(
            ok=True,
            port=port,
            remote_port=target_remote,
            command=cmd_preview,
            stdout=stdout,
            stderr=stderr,
            message=f"ADB tunnel ready ({cmd_preview}).",
        )

    if "no devices/emulators found" in combined or "device offline" in combined:
        return AdbForwardResult(
            ok=False,
            port=port,
            remote_port=target_remote,
            command=cmd_preview,
            stdout=stdout,
            stderr=stderr,
            error_code="no_device_connected",
            message=(
                "No Android device or emulator detected by ADB. "
                "Enable USB Debugging or start an Android Emulator first."
            ),
        )
    if "more than one device" in combined:
        return AdbForwardResult(
            ok=False,
            port=port,
            remote_port=target_remote,
            command=cmd_preview,
            stdout=stdout,
            stderr=stderr,
            error_code="multiple_devices",
            message="Multiple Android devices connected. Specify a target ADB serial.",
        )

    return AdbForwardResult(
        ok=False,
        port=port,
        remote_port=target_remote,
        command=cmd_preview,
        stdout=stdout,
        stderr=stderr,
        error_code="adb_forward_failed",
        message=stderr or stdout or f"ADB exited with code {proc.returncode}.",
    )


MeshEventCallback = Callable[[dict[str, Any]], Awaitable[None]]
SafetyEventCallback = Callable[[RemoteSafetyEvent], Awaitable[None]]
ArtifactEventCallback = Callable[[MeshArtifactPayload], Awaitable[None]]
DisconnectCallback = Callable[[str], Awaitable[None]]


class DroidPilotBridgeClient:
    """Async loopback-only WebSocket client implementing DroidPilot Mesh Protocol v3.1."""

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = DEFAULT_DROIDPILOT_PORT,
        token: str | None = None,
        url: str | None = None,
        connect_timeout_s: float = 8.0,
        request_timeout_s: float = 10.0,
        on_event: MeshEventCallback | None = None,
        on_safety_event: SafetyEventCallback | None = None,
        on_artifact: ArtifactEventCallback | None = None,
        on_disconnect: DisconnectCallback | None = None,
    ) -> None:
        validated_host, validated_port = validate_droidpilot_endpoint(
            host=host, port=port, url=url
        )
        self._host = validated_host
        self._port = validated_port
        self._token: SecretStr | None = None
        self._set_token(token)
        self.connect_timeout_s = connect_timeout_s
        self.request_timeout_s = request_timeout_s

        self.on_event = on_event
        self.on_safety_event = on_safety_event
        self.on_artifact = on_artifact
        self.on_disconnect = on_disconnect

        self._ws: ClientConnection | None = None
        self._recv_task: asyncio.Task[None] | None = None
        self._connected = False
        self._simulated = False
        self._closing = False
        self._last_error: str | None = None
        self._handshake: MeshHandshakeInfo | None = None
        self._protocol_version: str = MESH_PROTOCOL_VERSION
        self._pending_safety: RemoteSafetyEvent | None = None
        self._last_artifact: MeshArtifactPayload | None = None

        self._ack_waiters: dict[str, asyncio.Future[CommandAckFrame]] = {}
        self._handshake_waiters: dict[str, asyncio.Future[MeshHandshakeFrame]] = {}
        self._artifact_waiters: dict[str, asyncio.Future[MeshArtifactPayload]] = {}
        self._artifacts_by_corr: dict[str, MeshArtifactPayload] = {}
        self._artifact_order: deque[str] = deque(maxlen=128)

    def _set_token(self, token: str | None) -> None:
        cleaned = (token or "").strip()
        if cleaned:
            register_runtime_secret(cleaned)
            self._token = SecretStr(cleaned)
        else:
            self._token = None

    def _plain_token(self) -> str | None:
        if self._token is None:
            return None
        val = self._token.get_secret_value().strip()
        return val or None

    def _scrub(self, text: str) -> str:
        plain = self._plain_token()
        extras = (plain,) if plain else ()
        return redact_secrets(text, extras)

    @property
    def host(self) -> str:
        return self._host

    @property
    def port(self) -> int:
        return self._port

    @property
    def safe_endpoint(self) -> str:
        return format_safe_endpoint(self._host, self._port)

    @property
    def is_connected(self) -> bool:
        return self._connected and self._ws is not None

    @property
    def is_simulated(self) -> bool:
        return self._simulated and self.is_connected

    @property
    def handshake_info(self) -> MeshHandshakeInfo | None:
        return self._handshake

    @property
    def available_skills(self) -> list[DroidPilotSkillSpec]:
        if self._handshake is None:
            return []
        return list(self._handshake.available_skills)

    @property
    def pending_safety(self) -> RemoteSafetyEvent | None:
        return self._pending_safety

    @property
    def last_artifact(self) -> MeshArtifactPayload | None:
        return self._last_artifact

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def public_status(self) -> dict[str, Any]:
        """Safe status dictionary guaranteed free of the 192-bit pairing token."""
        hs = self._handshake
        return {
            "connected": self.is_connected,
            "simulated": self.is_simulated,
            "host": self._host,
            "port": self._port,
            "endpoint": self.safe_endpoint,
            "has_token": self._plain_token() is not None,
            "protocol_version": hs.protocol_version if hs else self._protocol_version,
            "device": hs.device if hs else "android",
            "device_model": hs.display_device_model if hs else "",
            "app_version": hs.app_version if hs else "",
            "accessibility_ready": hs.accessibility_ready if hs else False,
            "guardian_enabled": hs.guardian_enabled if hs else False,
            "available_skills": [s.model_dump(by_alias=True) for s in self.available_skills],
            "pending_safety": (
                self._pending_safety.model_dump(mode="json") if self._pending_safety else None
            ),
            "last_artifact": (
                self._last_artifact.model_dump(by_alias=True) if self._last_artifact else None
            ),
            "last_error": self._last_error,
        }

    async def connect(
        self,
        *,
        host: str | None = None,
        port: int | None = None,
        token: str | None = None,
        url: str | None = None,
        auto_ping: bool = True,
        auto_adb_forward: bool = False,
        remote_port: int | None = None,
        serial: str | None = None,
        simulated: bool = False,
    ) -> MeshHandshakeFrame | None:
        """Connect to DroidPilot over loopback WebSocket and optionally perform `PING_MESH`."""
        target_host = self._host if host is None else host
        target_port = self._port if port is None else port
        validated_host, validated_port = validate_droidpilot_endpoint(
            host=target_host, port=target_port, url=url
        )

        # Extract token from URL query if caller passed ws://127.0.0.1:8765?token=...
        effective_token = token
        if url is not None and effective_token is None:
            parsed = urlparse(url)
            qs = parse_qs(parsed.query)
            if qs.get("token"):
                effective_token = qs["token"][0]

        if self.is_connected:
            await self.disconnect()

        self._host = validated_host
        self._port = validated_port
        if effective_token is not None:
            self._set_token(effective_token)
        self._last_error = None
        self._simulated = simulated

        if auto_adb_forward:
            adb_res = await setup_adb_forward(
                port=self._port,
                remote_port=remote_port,
                serial=serial,
            )
            if not adb_res.ok:
                self._last_error = adb_res.message
                raise ConnectionError(adb_res.message)

        plain_token = self._plain_token()
        ws_url = self.safe_endpoint
        headers: dict[str, str] = {}
        if plain_token:
            ws_url = f"{self.safe_endpoint}?token={quote(plain_token, safe='')}"
            headers[DROIDPILOT_TOKEN_HEADER] = plain_token

        logger.info(
            "Connecting to DroidPilot Mesh at %s (auth=%s)",
            self.safe_endpoint,
            bool(headers),
        )
        self._closing = False
        try:
            ws = await ws_connect(
                ws_url,
                additional_headers=headers or None,
                open_timeout=self.connect_timeout_s,
                ping_interval=20,
                ping_timeout=20,
                proxy=None,
            )
        except (OSError, TimeoutError, InvalidHandshake, WebSocketException) as exc:
            safe_msg = self._scrub(str(exc))
            self._last_error = (
                f"Unable to connect to DroidPilot at {self.safe_endpoint}: {safe_msg}"
            )
            logger.warning("DroidPilot connection failed (%s): %s", self.safe_endpoint, safe_msg)
            raise ConnectionError(self._last_error) from None

        self._ws = ws
        self._connected = True
        self._recv_task = asyncio.create_task(self._recv_loop(), name="droidpilot-mesh-recv")

        if auto_ping:
            try:
                return await self.ping_mesh()
            except Exception as exc:
                self._last_error = self._scrub(str(exc))
                await self.disconnect()
                raise
        return None

    async def disconnect(self) -> None:
        """Close the live WebSocket connection and clean up background listeners."""
        self._closing = True
        self._connected = False
        self._simulated = False
        self._pending_safety = None

        ws = self._ws
        self._ws = None
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.close()

        task = self._recv_task
        self._recv_task = None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

        self._fail_pending_waiters(ConnectionError("DroidPilot bridge disconnected."))
        logger.info("Disconnected from DroidPilot Mesh (%s)", self.safe_endpoint)

    async def _send_json(self, payload: dict[str, Any]) -> None:
        if not self.is_connected or self._ws is None:
            raise ConnectionError("DroidPilot bridge is not connected.")
        try:
            await self._ws.send(json.dumps(payload, separators=(",", ":")))
        except (ConnectionClosed, OSError, WebSocketException) as exc:
            self._connected = False
            safe_msg = self._scrub(str(exc))
            self._last_error = f"Failed sending DroidPilot frame: {safe_msg}"
            raise ConnectionError(self._last_error) from None

    async def ping_mesh(
        self,
        *,
        correlation_id: str | None = None,
        timeout_s: float | None = None,
    ) -> MeshHandshakeFrame:
        """Execute exact DroidPilot v3.1 handshake: `PING_MESH` -> `MESH_HANDSHAKE`."""
        corr_id = correlation_id or new_id("mesh")
        req_id = new_id("req")
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[MeshHandshakeFrame] = loop.create_future()
        self._handshake_waiters[corr_id] = fut

        frame = {
            "type": "PING_MESH",
            "requestId": req_id,
            "correlationId": corr_id,
        }
        try:
            await self._send_json(frame)
            handshake = await asyncio.wait_for(
                fut, timeout=timeout_s if timeout_s is not None else self.request_timeout_s
            )
        except TimeoutError as exc:
            self._handshake_waiters.pop(corr_id, None)
            raise TimeoutError(
                f"Timed out waiting for MESH_HANDSHAKE from {self.safe_endpoint}."
            ) from exc
        finally:
            self._handshake_waiters.pop(corr_id, None)

        if not handshake.accepted:
            raise PermissionError("DroidPilot rejected MESH_HANDSHAKE.")

        self._handshake = handshake.mesh_handshake
        self._protocol_version = (
            handshake.protocol_version or handshake.mesh_handshake.protocol_version
        )
        logger.info(
            "DroidPilot MESH_HANDSHAKE accepted (protocol=%s, device=%s, skills=%d)",
            self._protocol_version,
            self._handshake.display_device_model,
            len(self._handshake.available_skills),
        )
        return handshake

    async def _send_command(
        self,
        payload: dict[str, Any],
        *,
        wait_for_ack: bool,
        timeout_s: float | None = None,
    ) -> CommandAckFrame | None:
        req_id = str(payload.get("requestId") or new_id("req"))
        payload["requestId"] = req_id

        fut: asyncio.Future[CommandAckFrame] | None = None
        if wait_for_ack:
            fut = asyncio.get_running_loop().create_future()
            self._ack_waiters[req_id] = fut

        try:
            await self._send_json(payload)
            if fut is None:
                return None
            return await asyncio.wait_for(
                fut, timeout=timeout_s if timeout_s is not None else self.request_timeout_s
            )
        except TimeoutError as exc:
            self._ack_waiters.pop(req_id, None)
            raise TimeoutError(
                f"Timed out waiting for COMMAND_ACK for {payload.get('type', 'command')}."
            ) from exc
        finally:
            self._ack_waiters.pop(req_id, None)

    async def start_mission(
        self,
        goal: str,
        run_mode: DroidPilotRunMode | str = DroidPilotRunMode.AUTO_ACT,
        *,
        correlation_id: str | None = None,
        request_id: str | None = None,
        wait_for_ack: bool = True,
        timeout_s: float | None = None,
    ) -> CommandAckFrame:
        """Dispatch `START_MISSION` to DroidPilot and await `COMMAND_ACK`."""
        cleaned_goal = goal.strip()
        if not cleaned_goal:
            raise ValueError("DroidPilot mission goal must not be empty.")
        normalized_mode = DroidPilotRunMode(str(run_mode)).value
        corr_id = correlation_id or new_id("mesh")
        req_id = request_id or new_id("req")

        payload = {
            "type": "START_MISSION",
            "goal": cleaned_goal,
            "runMode": normalized_mode,
            "correlationId": corr_id,
            "requestId": req_id,
        }
        ack = await self._send_command(payload, wait_for_ack=wait_for_ack, timeout_s=timeout_s)
        return ack or CommandAckFrame(
            accepted=True,
            command="START_MISSION",
            request_id=req_id,
            correlation_id=corr_id,
        )

    async def run_skill(
        self,
        skill_id: int,
        skill_name: str = "",
        parameters: dict[str, Any] | None = None,
        *,
        correlation_id: str | None = None,
        request_id: str | None = None,
        wait_for_ack: bool = True,
        timeout_s: float | None = None,
    ) -> CommandAckFrame:
        """Dispatch `RUN_SKILL` to DroidPilot and await `COMMAND_ACK`."""
        corr_id = correlation_id or new_id("mesh")
        req_id = request_id or new_id("req")
        resolved_name = skill_name.strip()
        if not resolved_name:
            for spec in self.available_skills:
                if spec.id == skill_id:
                    resolved_name = spec.name
                    break

        payload = {
            "type": "RUN_SKILL",
            "skillId": int(skill_id),
            "skillName": resolved_name,
            "parameters": dict(parameters or {}),
            "correlationId": corr_id,
            "requestId": req_id,
        }
        ack = await self._send_command(payload, wait_for_ack=wait_for_ack, timeout_s=timeout_s)
        return ack or CommandAckFrame(
            accepted=True,
            command="RUN_SKILL",
            request_id=req_id,
            correlation_id=corr_id,
        )

    async def pause_remote(
        self,
        *,
        correlation_id: str | None = None,
        wait_for_ack: bool = False,
        timeout_s: float | None = None,
    ) -> CommandAckFrame | None:
        """Send remote `PAUSE` control command to DroidPilot."""
        payload = {
            "type": "PAUSE",
            "requestId": new_id("req"),
            "correlationId": correlation_id or "",
        }
        return await self._send_command(payload, wait_for_ack=wait_for_ack, timeout_s=timeout_s)

    async def resume_remote(
        self,
        *,
        correlation_id: str | None = None,
        wait_for_ack: bool = False,
        timeout_s: float | None = None,
    ) -> CommandAckFrame | None:
        """Send remote `RESUME` control command to DroidPilot."""
        payload = {
            "type": "RESUME",
            "requestId": new_id("req"),
            "correlationId": correlation_id or "",
        }
        return await self._send_command(payload, wait_for_ack=wait_for_ack, timeout_s=timeout_s)

    async def approve_safety(
        self,
        *,
        correlation_id: str | None = None,
        confirmation_id: str | None = None,
        wait_for_ack: bool = True,
        timeout_s: float | None = None,
    ) -> CommandAckFrame | None:
        """Mirror explicit user approval from GhostOS Desktop HUD to DroidPilot."""
        active_safety = self._pending_safety
        corr = correlation_id or (active_safety.correlation_id if active_safety else "")
        conf = confirmation_id or (active_safety.confirmation_id if active_safety else "")
        payload: dict[str, Any] = {
            "type": "APPROVE_SAFETY",
            "requestId": new_id("req"),
            "correlationId": corr,
        }
        if conf:
            payload["confirmationId"] = conf
        ack = await self._send_command(payload, wait_for_ack=wait_for_ack, timeout_s=timeout_s)
        self._pending_safety = None
        return ack

    async def stop_remote(
        self,
        *,
        reason: str = "user_esc_kill_switch",
        correlation_id: str | None = None,
        wait_for_ack: bool = False,
        timeout_s: float | None = None,
    ) -> CommandAckFrame | None:
        """Immediately dispatch `STOP` to DroidPilot (used by Global Esc Kill Switch)."""
        active_safety = self._pending_safety
        corr = correlation_id or (active_safety.correlation_id if active_safety else "")
        payload = {
            "type": "STOP",
            "requestId": new_id("req"),
            "correlationId": corr,
            "reason": reason,
        }
        self._pending_safety = None
        return await self._send_command(payload, wait_for_ack=wait_for_ack, timeout_s=timeout_s)

    async def await_mesh_artifact(
        self,
        correlation_id: str,
        timeout_s: float = 60.0,
    ) -> MeshArtifactPayload:
        """Await the terminal `MESH_ARTIFACT` matching `correlation_id` without race conditions."""
        cached = self._artifacts_by_corr.get(correlation_id)
        if cached is not None:
            return cached

        fut = self._artifact_waiters.get(correlation_id)
        if fut is None or fut.done():
            fut = asyncio.get_running_loop().create_future()
            self._artifact_waiters[correlation_id] = fut

        try:
            return await asyncio.wait_for(asyncio.shield(fut), timeout=timeout_s)
        except TimeoutError as exc:
            raise TimeoutError(
                f"Timed out after {timeout_s:.1f}s waiting for MESH_ARTIFACT ({correlation_id})."
            ) from exc
        finally:
            if self._artifact_waiters.get(correlation_id) is fut and fut.done():
                self._artifact_waiters.pop(correlation_id, None)

    def _fail_pending_waiters(self, exc: Exception) -> None:
        for mapping in (self._handshake_waiters, self._ack_waiters, self._artifact_waiters):
            for fut in list(mapping.values()):
                if not fut.done():
                    fut.set_exception(exc)
            mapping.clear()

    async def _recv_loop(self) -> None:
        assert self._ws is not None
        ws = self._ws
        disconnect_reason = "closed"
        try:
            async for raw_frame in ws:
                if isinstance(raw_frame, bytes):
                    raw_text = raw_frame.decode("utf-8", errors="replace")
                else:
                    raw_text = str(raw_frame)
                try:
                    data = json.loads(raw_text)
                except json.JSONDecodeError:
                    logger.debug("Ignoring non-JSON DroidPilot frame.")
                    continue
                if not isinstance(data, dict):
                    continue
                await self._dispatch_incoming(data)
        except asyncio.CancelledError:
            raise
        except ConnectionClosed as exc:
            disconnect_reason = f"connection_closed:{exc.code}"
        except Exception as exc:  # pragma: no cover - defensive background loop guard
            disconnect_reason = self._scrub(str(exc))
            logger.warning("DroidPilot listener stopped unexpectedly: %s", disconnect_reason)
        finally:
            was_connected = self._connected
            self._connected = False
            self._fail_pending_waiters(
                ConnectionError(f"DroidPilot connection closed ({disconnect_reason}).")
            )
            if was_connected and not self._closing and self.on_disconnect is not None:
                with contextlib.suppress(Exception):
                    await self.on_disconnect(disconnect_reason)

    async def _dispatch_incoming(self, data: dict[str, Any]) -> None:
        msg_type = str(data.get("type") or "").upper()

        if msg_type == "MESH_HANDSHAKE":
            try:
                frame = MeshHandshakeFrame.model_validate(data)
            except Exception as exc:
                logger.warning("Malformed MESH_HANDSHAKE frame: %s", exc)
            else:
                self._handshake = frame.mesh_handshake
                self._protocol_version = (
                    frame.protocol_version or frame.mesh_handshake.protocol_version
                )
                waiter = self._handshake_waiters.get(frame.correlation_id)
                if waiter is None and self._handshake_waiters:
                    first_key = next(iter(self._handshake_waiters))
                    waiter = self._handshake_waiters.get(first_key)
                if waiter is not None and not waiter.done():
                    waiter.set_result(frame)

        elif msg_type == "COMMAND_ACK":
            try:
                ack = CommandAckFrame.model_validate(data)
            except Exception as exc:
                logger.warning("Malformed COMMAND_ACK frame: %s", exc)
            else:
                waiter = self._ack_waiters.get(ack.request_id)
                if waiter is None and self._ack_waiters and ack.correlation_id:
                    # Fallback if DroidPilot echoed only correlationId
                    first_key = next(iter(self._ack_waiters))
                    waiter = self._ack_waiters.get(first_key)
                if waiter is not None and not waiter.done():
                    waiter.set_result(ack)

        elif msg_type == "MESH_ARTIFACT":
            try:
                art_frame = MeshArtifactFrame.model_validate(data)
            except Exception as exc:
                logger.warning("Malformed MESH_ARTIFACT frame: %s", exc)
            else:
                artifact = art_frame.mesh_artifact
                corr_id = art_frame.correlation_id or artifact.correlation_id
                if not artifact.correlation_id and corr_id:
                    artifact = artifact.model_copy(update={"correlation_id": corr_id})
                self._last_artifact = artifact
                if corr_id:
                    if len(self._artifact_order) == self._artifact_order.maxlen:
                        evicted = self._artifact_order.popleft()
                        self._artifacts_by_corr.pop(evicted, None)
                    self._artifact_order.append(corr_id)
                    self._artifacts_by_corr[corr_id] = artifact
                if (
                    self._pending_safety is not None
                    and (
                        not corr_id
                        or not self._pending_safety.correlation_id
                        or self._pending_safety.correlation_id == corr_id
                    )
                ):
                    self._pending_safety = None

                waiter = self._artifact_waiters.get(corr_id)
                if waiter is not None and not waiter.done():
                    waiter.set_result(artifact)

                if self.on_artifact is not None:
                    with contextlib.suppress(Exception):
                        await self.on_artifact(artifact)

        elif msg_type in {"SAFETY_PAUSE", "GUARDIAN_ALERT"}:
            safety_event = self._parse_safety_event(msg_type, data)
            if safety_event.requires_approval or msg_type == "SAFETY_PAUSE":
                self._pending_safety = safety_event
            if self.on_safety_event is not None:
                with contextlib.suppress(Exception):
                    await self.on_safety_event(safety_event)

        if self.on_event is not None:
            with contextlib.suppress(Exception):
                await self.on_event(data)

    @staticmethod
    def _parse_safety_event(msg_type: str, data: dict[str, Any]) -> RemoteSafetyEvent:
        nested = data.get("safetyPrompt") or data.get("guardianAlert") or {}
        if not isinstance(nested, dict):
            nested = {}

        def _pick(*keys: str, default: str = "") -> str:
            for key in keys:
                val = data.get(key)
                if val is not None and str(val).strip():
                    return str(val).strip()
                val_nested = nested.get(key)
                if val_nested is not None and str(val_nested).strip():
                    return str(val_nested).strip()
            return default

        requires_raw = data.get("requiresApproval", nested.get("requiresApproval"))
        requires_approval = (
            bool(requires_raw) if requires_raw is not None else (msg_type == "SAFETY_PAUSE")
        )
        event_kind: Literal["SAFETY_PAUSE", "GUARDIAN_ALERT"] = (
            "GUARDIAN_ALERT" if msg_type == "GUARDIAN_ALERT" else "SAFETY_PAUSE"
        )
        return RemoteSafetyEvent(
            event_type=event_kind,
            correlation_id=_pick("correlationId", "correlation_id"),
            confirmation_id=_pick("confirmationId", "confirmation_id", default=new_id("rsafe")),
            risk_level=_pick("riskLevel", "severity", "risk_level", default="HIGH").upper(),
            title=_pick(
                "title",
                default=(
                    "DroidPilot Guardian Alert"
                    if event_kind == "GUARDIAN_ALERT"
                    else "Android Safety Gate · Confirmation Required"
                ),
            ),
            reason=_pick(
                "reason",
                "message",
                "description",
                default="DroidPilot paused before a sensitive action on Android.",
            ),
            action_summary=_pick(
                "actionSummary",
                "action_summary",
                "commandPreview",
                "action",
                "summary",
            ),
            package_name=_pick("packageName", "package_name", "appName"),
            target_label=_pick("targetLabel", "target_label", "target"),
            requires_approval=requires_approval,
        )


# ==============================================================================
# Deterministic Loopback MockDroidPilotServer (Tests & Live Simulation Mode)
# ==============================================================================

_SENSITIVE_GOAL_RE = re.compile(
    r"\b(checkout|bayar|pay|payment|transfer|beli|purchase|delete|hapus|kirim|send|otp|pin)\b",
    re.IGNORECASE,
)

DEFAULT_MOCK_ANDROID_SKILLS: list[dict[str, Any]] = [
    {
        "id": 42,
        "name": "compare_marketplace_prices",
        "parameterKeys": ["query", "budget"],
    },
    {
        "id": 43,
        "name": "read_latest_whatsapp",
        "parameterKeys": ["contact"],
    },
    {
        "id": 44,
        "name": "android_checkout_order",
        "parameterKeys": ["item", "amount"],
    },
]


class MockDroidPilotServer:
    """Real loopback WebSocket server speaking exact DroidPilot v3.1 JSON for tests & demos."""

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        token: str | None = None,
        device_model: str = "Pixel 9 Pro (Simulated)",
        app_version: str = "3.0.0",
        protocol_version: str = MESH_PROTOCOL_VERSION,
        available_skills: list[dict[str, Any]] | None = None,
        step_delay_s: float = 0.05,
        require_safety_approval: bool = False,
        emit_guardian_alert: bool = False,
        custom_artifact_factory: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.host = validate_loopback_host(host)
        self._requested_port = port
        self._port = port
        self._token = (token or "").strip() or None
        if self._token:
            register_runtime_secret(self._token)
        self.device_model = device_model
        self.app_version = app_version
        self.protocol_version = protocol_version
        self.available_skills = (
            list(available_skills)
            if available_skills is not None
            else [dict(s) for s in DEFAULT_MOCK_ANDROID_SKILLS]
        )
        self.step_delay_s = max(0.0, step_delay_s)
        self.require_safety_approval = require_safety_approval
        self.emit_guardian_alert = emit_guardian_alert
        self.custom_artifact_factory = custom_artifact_factory

        self._server: WsServer | None = None
        self._active_tasks: dict[str, asyncio.Task[None]] = {}
        self._safety_events: dict[str, asyncio.Event] = {}
        self._safety_decisions: dict[str, Literal["approve", "stop"]] = {}
        self._paused: dict[str, asyncio.Event] = {}
        self.received_messages: list[dict[str, Any]] = []
        self.stop_commands: list[dict[str, Any]] = []
        self.approve_commands: list[dict[str, Any]] = []

    @property
    def port(self) -> int:
        return self._port

    @property
    def token(self) -> str | None:
        return self._token

    @property
    def safe_endpoint(self) -> str:
        return format_safe_endpoint(self.host, self._port)

    async def start(self) -> None:
        if self._server is not None:
            return
        self._server = await ws_serve(
            self._handle_client,
            self.host,
            self._requested_port,
            process_request=self._authenticate_request,
        )
        if self._server.sockets:
            self._port = int(self._server.sockets[0].getsockname()[1])
        logger.info("MockDroidPilotServer listening at %s", self.safe_endpoint)

    async def stop(self) -> None:
        for task in list(self._active_tasks.values()):
            task.cancel()
        for task in list(self._active_tasks.values()):
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._active_tasks.clear()
        self._safety_events.clear()
        self._safety_decisions.clear()
        self._paused.clear()

        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def __aenter__(self) -> MockDroidPilotServer:
        await self.start()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.stop()

    def _authenticate_request(self, connection: ServerConnection, request: Any) -> Any:
        if self._token is None:
            return None
        parsed = urlparse(str(getattr(request, "path", "")))
        qs_token = (parse_qs(parsed.query).get("token") or [""])[0].strip()
        hdr_token = str(request.headers.get(DROIDPILOT_TOKEN_HEADER, "")).strip()
        candidate = qs_token or hdr_token
        if not candidate or not hmac.compare_digest(candidate, self._token):
            return connection.respond(
                HTTPStatus.UNAUTHORIZED,
                "Unauthorized DroidPilot mesh token.\n",
            )
        return None

    async def _handle_client(self, ws: ServerConnection) -> None:
        try:
            async for raw in ws:
                data = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8"))
                if not isinstance(data, dict):
                    continue
                self.received_messages.append(data)
                await self._handle_frame(ws, data)
        except ConnectionClosed:
            pass

    async def _handle_frame(self, ws: ServerConnection, msg: dict[str, Any]) -> None:
        msg_type = str(msg.get("type") or "").upper()
        req_id = str(msg.get("requestId") or "")
        corr_id = str(msg.get("correlationId") or new_id("corr"))

        if msg_type == "PING_MESH":
            await ws.send(
                json.dumps(
                    {
                        "type": "MESH_HANDSHAKE",
                        "accepted": True,
                        "protocolVersion": self.protocol_version,
                        "correlationId": corr_id,
                        "requestId": req_id,
                        "meshHandshake": {
                            "device": "android",
                            "deviceModel": self.device_model,
                            "appVersion": self.app_version,
                            "protocolVersion": self.protocol_version,
                            "accessibilityReady": True,
                            "guardianEnabled": True,
                            "availableSkills": self.available_skills,
                        },
                    }
                )
            )
            return

        if msg_type in {"RUN_SKILL", "START_MISSION"}:
            await ws.send(
                json.dumps(
                    {
                        "type": "COMMAND_ACK",
                        "accepted": True,
                        "command": msg_type,
                        "requestId": req_id,
                        "correlationId": corr_id,
                        "message": f"{msg_type} accepted by DroidPilot",
                    }
                )
            )
            resume_ev = asyncio.Event()
            resume_ev.set()
            self._paused[corr_id] = resume_ev
            task = asyncio.create_task(self._run_simulated_job(ws, msg, corr_id))
            self._active_tasks[corr_id] = task
            return

        if msg_type == "APPROVE_SAFETY":
            self.approve_commands.append(msg)
            await ws.send(
                json.dumps(
                    {
                        "type": "COMMAND_ACK",
                        "accepted": True,
                        "command": "APPROVE_SAFETY",
                        "requestId": req_id,
                        "correlationId": corr_id,
                        "message": "Safety approval received",
                    }
                )
            )
            target_corr = corr_id if corr_id in self._safety_events else None
            if target_corr is None and self._safety_events:
                target_corr = next(iter(self._safety_events))
            if target_corr is not None:
                self._safety_decisions[target_corr] = "approve"
                self._safety_events[target_corr].set()
            return

        if msg_type == "STOP":
            self.stop_commands.append(msg)
            await ws.send(
                json.dumps(
                    {
                        "type": "COMMAND_ACK",
                        "accepted": True,
                        "command": "STOP",
                        "requestId": req_id,
                        "correlationId": corr_id,
                        "message": "Stopped active Android execution",
                    }
                )
            )
            cancelled_corrs: list[str] = []
            for key, ev in list(self._safety_events.items()):
                self._safety_decisions[key] = "stop"
                ev.set()
            for key, task in list(self._active_tasks.items()):
                if not task.done():
                    task.cancel()
                    cancelled_corrs.append(key)
            for key in cancelled_corrs:
                with contextlib.suppress(Exception):
                    await ws.send(
                        json.dumps(
                            {
                                "type": "MESH_ARTIFACT",
                                "correlationId": key,
                                "protocolVersion": self.protocol_version,
                                "meshArtifact": {
                                    "correlationId": key,
                                    "sourceDevice": "android",
                                    "mode": "AUTO_ACT",
                                    "status": "CANCELLED",
                                    "summary": "Android mission cancelled by remote STOP.",
                                    "structuredPayloadJson": json.dumps(
                                        {"cancelled": True, "reason": msg.get("reason", "stop")}
                                    ),
                                    "timestampMs": int(time.time() * 1000),
                                },
                            }
                        )
                    )
            return

        if msg_type == "PAUSE":
            for ev in self._paused.values():
                ev.clear()
            await ws.send(
                json.dumps(
                    {
                        "type": "COMMAND_ACK",
                        "accepted": True,
                        "command": "PAUSE",
                        "requestId": req_id,
                        "correlationId": corr_id,
                    }
                )
            )
            return

        if msg_type == "RESUME":
            for ev in self._paused.values():
                ev.set()
            await ws.send(
                json.dumps(
                    {
                        "type": "COMMAND_ACK",
                        "accepted": True,
                        "command": "RESUME",
                        "requestId": req_id,
                        "correlationId": corr_id,
                    }
                )
            )

    async def _run_simulated_job(
        self,
        ws: ServerConnection,
        msg: dict[str, Any],
        corr_id: str,
    ) -> None:
        try:
            if self.step_delay_s > 0:
                await asyncio.sleep(self.step_delay_s)

            pause_ev = self._paused.get(corr_id)
            if pause_ev is not None:
                await pause_ev.wait()

            msg_type = str(msg.get("type") or "").upper()
            goal = str(msg.get("goal") or msg.get("skillName") or "")
            should_pause = self.require_safety_approval or bool(_SENSITIVE_GOAL_RE.search(goal))

            if should_pause:
                conf_id = new_id("asafe")
                ev = asyncio.Event()
                self._safety_events[corr_id] = ev
                event_type = "GUARDIAN_ALERT" if self.emit_guardian_alert else "SAFETY_PAUSE"
                await ws.send(
                    json.dumps(
                        {
                            "type": event_type,
                            "correlationId": corr_id,
                            "confirmationId": conf_id,
                            "riskLevel": "HIGH",
                            "title": "DroidPilot Safety Gate · Sensitive Android Action",
                            "reason": (
                                f"Android DroidPilot paused before executing sensitive action: "
                                f"'{goal or 'Confirm Payment'}'."
                            ),
                            "actionSummary": f"Tap 'Confirm & Pay' ({goal or 'Checkout'})",
                            "packageName": "com.tokopedia.tkpd",
                            "targetLabel": "Confirm & Pay",
                            "requiresApproval": True,
                        }
                    )
                )
                await ev.wait()
                decision = self._safety_decisions.pop(corr_id, "stop")
                self._safety_events.pop(corr_id, None)
                if decision != "approve":
                    await ws.send(
                        json.dumps(
                            {
                                "type": "MESH_ARTIFACT",
                                "correlationId": corr_id,
                                "protocolVersion": self.protocol_version,
                                "meshArtifact": {
                                    "correlationId": corr_id,
                                    "sourceDevice": "android",
                                    "mode": (
                                        "SKILL_REPLAY"
                                        if msg_type == "RUN_SKILL"
                                        else str(msg.get("runMode") or "AUTO_ACT")
                                    ),
                                    "status": "CANCELLED",
                                    "summary": (
                                        "Sensitive Android action rejected from GhostOS HUD."
                                    ),
                                    "structuredPayloadJson": json.dumps(
                                        {"cancelled": True, "safetyRejected": True}
                                    ),
                                    "timestampMs": int(time.time() * 1000),
                                },
                            }
                        )
                    )
                    return

            if self.custom_artifact_factory is not None:
                artifact_obj = self.custom_artifact_factory(msg)
            else:
                artifact_obj = self._build_default_artifact(msg, corr_id)

            await ws.send(
                json.dumps(
                    {
                        "type": "MESH_ARTIFACT",
                        "correlationId": corr_id,
                        "protocolVersion": self.protocol_version,
                        "meshArtifact": artifact_obj,
                    }
                )
            )
        except asyncio.CancelledError:
            raise
        except ConnectionClosed:
            pass
        finally:
            self._active_tasks.pop(corr_id, None)
            self._paused.pop(corr_id, None)

    @staticmethod
    def _build_default_artifact(msg: dict[str, Any], corr_id: str) -> dict[str, Any]:
        msg_type = str(msg.get("type") or "").upper()
        if msg_type == "RUN_SKILL":
            skill_name = str(msg.get("skillName") or f"skill_{msg.get('skillId', 0)}")
            params = msg.get("parameters") or {}
            query = str(params.get("query") or params.get("item") or skill_name)
            payload = {
                "skillId": msg.get("skillId"),
                "skillName": skill_name,
                "topPick": f"{query} · Samsung 990 PRO 1TB (Rp1.495.000 · Official Store)",
                "bestPrice": "Rp1.495.000",
                "store": "Tokopedia Official Store",
                "rating": 4.9,
                "parameters": params,
            }
            return {
                "correlationId": corr_id,
                "sourceDevice": "android",
                "mode": "SKILL_REPLAY",
                "status": "SUCCESS",
                "summary": (
                    f"Skill '{skill_name}' completed on Android. "
                    f"Top pick: {payload['topPick']}."
                ),
                "structuredPayloadJson": json.dumps(payload),
                "timestampMs": int(time.time() * 1000),
            }

        run_mode = str(msg.get("runMode") or "AUTO_ACT")
        goal = str(msg.get("goal") or "Android mission")
        if run_mode == "RESEARCH_COMPARE":
            payload = {
                "query": goal,
                "topPick": "Samsung 990 PRO 1TB NVMe — Rp1.495.000 (Tokopedia Official, 4.9★)",
                "bestPrice": "Rp1.495.000",
                "store": "Tokopedia Official",
                "options": [
                    {
                        "name": "Samsung 990 PRO 1TB NVMe",
                        "price": "Rp1.495.000",
                        "store": "Tokopedia Official",
                        "rating": 4.9,
                    },
                    {
                        "name": "WD Black SN850X 1TB NVMe",
                        "price": "Rp1.549.000",
                        "store": "Shopee Mall",
                        "rating": 4.9,
                    },
                ],
            }
            summary = (
                "Compared 2 Android marketplace listings. "
                f"Top pick: {payload['topPick']}."
            )
        else:
            payload = {
                "goal": goal,
                "topPick": f"Completed '{goal}' on Android",
                "verified": True,
            }
            summary = f"DroidPilot completed '{goal}' cleanly on Android."

        return {
            "correlationId": corr_id,
            "sourceDevice": "android",
            "mode": run_mode,
            "status": "SUCCESS",
            "summary": summary,
            "structuredPayloadJson": json.dumps(payload),
            "timestampMs": int(time.time() * 1000),
        }
