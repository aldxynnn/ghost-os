"""Shared Pydantic v2 schemas for GhostOS backend, HUD WebSocket, and recovery modules."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ghost_os.config import ProviderName


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(tz=UTC).isoformat()


def new_id(prefix: str) -> str:
    """Generate a compact deterministic-prefix correlation identifier."""
    return f"{prefix}_{uuid4().hex[:12]}"


class AgentMode(StrEnum):
    """Execution mode selected by the user."""

    AUTO_ACT = "AUTO_ACT"
    COPILOT_AR = "COPILOT_AR"


class AgentPhase(StrEnum):
    """Live telemetry phase rendered in the Dynamic Pill HUD."""

    IDLE = "IDLE"
    OBSERVING = "OBSERVING"
    FAST_LOCAL = "FAST_LOCAL"
    AI_PLANNING = "AI_PLANNING"
    SAFETY_PAUSE = "SAFETY_PAUSE"
    ACTING = "ACTING"
    GUIDING = "GUIDING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


class ActionType(StrEnum):
    """Supported OS automation actions."""

    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    RIGHT_CLICK = "right_click"
    TYPE = "type"
    HOTKEY = "hotkey"
    SCROLL = "scroll"
    OPEN_APP = "open_app"
    FOCUS_WINDOW = "focus_window"
    WAIT = "wait"
    DONE = "done"


class RiskLevel(StrEnum):
    """Severity classification returned by SafetyGuard."""

    SAFE = "SAFE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class SafetyStatus(StrEnum):
    """Safety gate decision status."""

    ALLOW = "ALLOW"
    SAFETY_PAUSE = "SAFETY_PAUSE"


class Rect(BaseModel):
    """Screen-space bounding box rectangle in Windows physical pixels."""

    model_config = ConfigDict(frozen=True)

    left: int
    top: int
    right: int
    bottom: int

    @model_validator(mode="after")
    def _validate_bounds(self) -> Rect:
        if self.right < self.left or self.bottom < self.top:
            raise ValueError(
                f"Invalid Rect bounds: ({self.left}, {self.top}, {self.right}, {self.bottom})"
            )
        return self

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def area(self) -> int:
        return self.width * self.height

    @property
    def center(self) -> tuple[int, int]:
        return (self.left + self.width // 2, self.top + self.height // 2)

    def is_visible_size(self, min_px: int = 2) -> bool:
        return self.width >= min_px and self.height >= min_px

    def to_compact_list(self) -> list[int]:
        return [self.left, self.top, self.right, self.bottom]


class UIElementNode(BaseModel):
    """Raw Windows UI Automation Accessibility Tree node."""

    control_type: str = Field(default="Unknown", max_length=64)
    name: str = Field(default="", max_length=1024)
    automation_id: str = Field(default="", max_length=256)
    class_name: str = Field(default="", max_length=256)
    value: str = Field(default="", max_length=1024)
    rect: Rect
    is_enabled: bool = True
    is_offscreen: bool = False
    is_visible: bool = True
    is_keyboard_focusable: bool = False
    has_keyboard_focus: bool = False
    is_password: bool = False
    is_dialog: bool = False
    children: list[UIElementNode] = Field(default_factory=list)


class WindowSnapshot(BaseModel):
    """Raw snapshot produced by the OS observer before compact serialization."""

    window_title: str = ""
    process_name: str = ""
    window_handle: int = 0
    window_rect: Rect = Field(default_factory=lambda: Rect(left=0, top=0, right=1920, bottom=1080))
    open_windows: list[str] = Field(default_factory=list)
    root: UIElementNode | None = None
    captured_at: str = Field(default_factory=utc_now_iso)


class CompactElement(BaseModel):
    """Token-compressed interactive or informative UI element."""

    ref: str = Field(description="Short deterministic handle, e.g. e1, e2.")
    role: str = Field(description="Compact control role, e.g. btn, edit, link, menu, dlg.")
    name: str = ""
    aid: str = ""
    val: str = ""
    rect: Rect
    focused: bool = False
    enabled: bool = True
    password: bool = False
    in_dialog: bool = False
    depth: int = 0

    def to_token_dict(self) -> dict[str, Any]:
        """Minimal JSON dict omitting empty/default fields to save LLM tokens."""
        payload: dict[str, Any] = {
            "r": self.ref,
            "t": self.role,
            "b": self.rect.to_compact_list(),
        }
        if self.name:
            payload["n"] = self.name
        if self.aid:
            payload["id"] = self.aid
        if self.val:
            payload["v"] = "[PASSWORD]" if self.password else self.val
        if self.focused:
            payload["f"] = 1
        if not self.enabled:
            payload["d"] = 1
        if self.password:
            payload["pw"] = 1
        if self.in_dialog:
            payload["dlg"] = 1
        return payload


class CompactScreenState(BaseModel):
    """Token-efficient serialized desktop view with deterministic screen hash."""

    window_title: str = ""
    process_name: str = ""
    window_rect: Rect = Field(default_factory=lambda: Rect(left=0, top=0, right=1920, bottom=1080))
    open_windows: list[str] = Field(default_factory=list)
    elements: list[CompactElement] = Field(default_factory=list)
    screen_hash: str = Field(description="Deterministic SHA-256 hash of semantic screen state.")
    structure_hash: str = Field(description="Hash ignoring mutable text values/focus.")
    raw_node_count: int = 0
    kept_node_count: int = 0
    has_canvas_or_webview: bool = False
    is_sparse_tree: bool = False
    captured_at: str = Field(default_factory=utc_now_iso)

    def find_by_ref(self, ref: str | None) -> CompactElement | None:
        if not ref:
            return None
        for element in self.elements:
            if element.ref == ref:
                return element
        return None

    def to_prompt_dict(self) -> dict[str, Any]:
        """Ultra-compact dictionary suitable for LLM JSON context injection."""
        return {
            "win": self.window_title,
            "proc": self.process_name,
            "bounds": self.window_rect.to_compact_list(),
            "hash": self.screen_hash[:12],
            "els": [el.to_token_dict() for el in self.elements],
        }


class VisionFrame(BaseModel):
    """Compressed screenshot payload used when UIA tree requires Vision Fallback."""

    mime_type: Literal["image/jpeg", "image/webp"] = "image/jpeg"
    base64_data: str
    width: int
    height: int
    original_width: int
    original_height: int
    byte_size: int
    reason: str = ""


class PlannedAction(BaseModel):
    """Single structured step returned by a planner or local recovery engine."""

    action: ActionType
    target_ref: str | None = Field(default=None, max_length=16)
    target_rect: Rect | None = None
    target_label: str = Field(default="", max_length=200)
    text: str | None = Field(default=None, max_length=4000)
    keys: list[str] = Field(default_factory=list, max_length=6)
    scroll_delta: int = Field(default=0, ge=-2400, le=2400)
    app_name: str | None = Field(default=None, max_length=256)
    app_args: list[str] = Field(default_factory=list, max_length=16)
    window_title: str | None = Field(default=None, max_length=256)
    wait_ms: int = Field(default=300, ge=0, le=15000)
    instruction: str = Field(default="", max_length=320)
    thought: str = Field(default="", max_length=600)
    source: Literal[
        "llm",
        "mock",
        "local_normalizer",
        "local_popup",
        "local_recovery",
        "local_skill",
    ] = "llm"
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    safety_approval_token: str | None = Field(default=None, exclude=True)

    @field_validator("keys")
    @classmethod
    def _normalize_keys(cls, keys: list[str]) -> list[str]:
        return [k.strip().lower() for k in keys if k.strip()]


class SafetyDecision(BaseModel):
    """Evaluation returned by SafetyGuard prior to executing any action."""

    status: SafetyStatus
    risk_level: RiskLevel = RiskLevel.SAFE
    category: str = "safe"
    reason: str = ""
    matched_rules: list[str] = Field(default_factory=list)
    summary: str = ""
    requires_confirmation: bool = False
    confirmation_id: str | None = None

    @property
    def is_paused(self) -> bool:
        return self.status == SafetyStatus.SAFETY_PAUSE


class ExecutionResult(BaseModel):
    """Result produced by ActionExecutor."""

    success: bool
    action: ActionType
    message: str = ""
    click_point: tuple[int, int] | None = None
    dry_run: bool = False
    error_code: str | None = None
    duration_ms: float = 0.0


class HighlightPayload(BaseModel):
    """AR overlay highlight & Ghost Cursor telemetry payload forwarded to Electron Window 2."""

    visible: bool = False
    rect: Rect | None = None
    prev_rect: Rect | None = None
    label: str = ""
    instruction: str = ""
    step_index: int = 0
    total_steps: int | None = None
    variant: Literal["active", "guide", "safety", "verified", "error"] = "active"
    target_ref: str | None = None
    action: ActionType | None = None
    action_badge: str = ""
    action_seq: int = 0
    is_skill_replay: bool = False
    window_title: str = ""


class StepTraceEntry(BaseModel):
    """Compact log item shown inside the HUD timeline drawer."""

    step: int
    phase: AgentPhase
    title: str
    detail: str = ""
    source: Literal[
        "system", "local", "llm", "mock", "safety", "user", "skill", "mesh"
    ] = "system"
    tokens_used: int = 0
    tokens_saved_estimate: int = 0
    verified: bool | None = None
    duration_ms: float = 0.0
    timestamp: str = Field(default_factory=utc_now_iso)


class SafetyPromptPayload(BaseModel):
    """Card rendered inside the HUD when SafetyGuard triggers SAFETY_PAUSE."""

    confirmation_id: str
    run_id: str
    step: int
    risk_level: RiskLevel
    category: str
    reason: str
    summary: str
    matched_rules: list[str]
    action: ActionType
    target_label: str = ""
    target_rect: Rect | None = None
    window_title: str = ""
    command_preview: str = ""


class RuntimeMetrics(BaseModel):
    """Live efficiency telemetry displayed on the Dynamic Pill."""

    total_steps: int = 0
    local_zero_token_actions: int = 0
    llm_calls: int = 0
    vision_fallbacks: int = 0
    popups_intercepted: int = 0
    safety_pauses: int = 0
    recoveries_triggered: int = 0
    tokens_used: int = 0
    tokens_saved_estimate: int = 0


# ==============================================================================
# Strict Pydantic WebSocket Protocol (HUD <-> Backend)
# ==============================================================================


class StartTaskMessage(BaseModel):
    type: Literal["start_task"]
    prompt: str = Field(min_length=1, max_length=2000)
    mode: AgentMode = AgentMode.AUTO_ACT
    max_steps: int | None = Field(default=None, ge=1, le=50)

    @field_validator("prompt")
    @classmethod
    def _strip_prompt(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Task prompt must not be empty.")
        return cleaned


class SafetyResponseMessage(BaseModel):
    type: Literal["safety_response"]
    confirmation_id: str = Field(min_length=4, max_length=64)
    decision: Literal["approve", "reject"]


class CopilotAdvanceMessage(BaseModel):
    type: Literal["copilot_advance"]
    action: Literal["next", "skip", "complete"] = "next"


class EmergencyStopMessage(BaseModel):
    type: Literal["emergency_stop"]
    reason: str = Field(default="user_hotkey_esc", max_length=120)


class ReplanTaskMessage(BaseModel):
    """Mid-flight voice or text interrupt that steers an active session without restarting."""

    type: Literal["replan_task"]
    instruction: str = Field(min_length=1, max_length=2000)
    source: Literal["voice", "text"] = "voice"

    @field_validator("instruction")
    @classmethod
    def _strip_instruction(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Replan instruction must not be empty.")
        return cleaned


class UpdateConfigMessage(BaseModel):
    type: Literal["update_config"]
    provider: ProviderName | None = None
    base_url: str | None = Field(default=None, max_length=512)
    model: str | None = Field(default=None, max_length=128)
    api_key: str | None = Field(default=None, max_length=512)
    clear_api_key: bool = False
    max_steps: int | None = Field(default=None, ge=1, le=50)
    step_delay_ms: int | None = Field(default=None, ge=0, le=5000)
    enable_vision_fallback: bool | None = None
    enable_local_popup_interceptor: bool | None = None
    enable_start_state_normalizer: bool | None = None
    dry_run: bool | None = None


class MeshSafetyResponseMessage(BaseModel):
    """Mirror an explicit Approve/Reject decision from Windows HUD to DroidPilot Android."""

    type: Literal["mesh_safety_response"]
    decision: Literal["approve", "reject"]
    confirmation_id: str | None = Field(default=None, max_length=64)


class PingMessage(BaseModel):
    type: Literal["ping"]
    ts: float | None = None


class RequestStateMessage(BaseModel):
    type: Literal["get_state"]


HudInboundMessage = Annotated[
    StartTaskMessage
    | SafetyResponseMessage
    | MeshSafetyResponseMessage
    | CopilotAdvanceMessage
    | EmergencyStopMessage
    | ReplanTaskMessage
    | UpdateConfigMessage
    | PingMessage
    | RequestStateMessage,
    Field(discriminator="type"),
]


class StateEventMessage(BaseModel):
    type: Literal["state_update"] = "state_update"
    run_id: str | None = None
    active: bool = False
    mode: AgentMode = AgentMode.AUTO_ACT
    phase: AgentPhase = AgentPhase.IDLE
    prompt: str = ""
    step: int = 0
    max_steps: int = 15
    status_text: str = "Ready"
    skill_slug: str | None = None
    replan_count: int = 0
    highlight: HighlightPayload = Field(default_factory=HighlightPayload)
    safety_prompt: SafetyPromptPayload | None = None
    metrics: RuntimeMetrics = Field(default_factory=RuntimeMetrics)
    config: dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(default_factory=utc_now_iso)


class TraceEventMessage(BaseModel):
    type: Literal["trace_entry"] = "trace_entry"
    run_id: str
    entry: StepTraceEntry


class ErrorEventMessage(BaseModel):
    type: Literal["error"] = "error"
    code: str
    message: str
    timestamp: str = Field(default_factory=utc_now_iso)


class PongEventMessage(BaseModel):
    type: Literal["pong"] = "pong"
    ts: float | None = None
    server_ts: str = Field(default_factory=utc_now_iso)
