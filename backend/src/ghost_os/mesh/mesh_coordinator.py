"""Cross-device MeshCoordinator orchestrating Windows GhostOS <-> Android DroidPilot v3.1."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from ghost_os.bridge.droidpilot_bridge import (
    DEFAULT_DROIDPILOT_PORT,
    DroidPilotArtifactStatus,
    DroidPilotBridgeClient,
    DroidPilotRunMode,
    DroidPilotSkillSpec,
    MeshArtifactPayload,
    MockDroidPilotServer,
    RemoteSafetyEvent,
    generate_mesh_token,
)
from ghost_os.orchestrator.agent_orchestrator import AgentOrchestrator, RunSummary
from ghost_os.schemas import (
    AgentMode,
    AgentPhase,
    HighlightPayload,
    RuntimeMetrics,
    StateEventMessage,
    StepTraceEntry,
    TraceEventMessage,
    new_id,
    utc_now_iso,
)

logger = logging.getLogger(__name__)

MeshHandoffStage = Literal[
    "idle",
    "windows_dispatch",
    "android_running",
    "android_safety_pause",
    "handoff_to_windows",
    "windows_running",
    "completed",
    "stopped",
    "failed",
]

MeshStatusCallback = Callable[[dict[str, Any]], Awaitable[None]]
StateCallback = Callable[[StateEventMessage], Awaitable[None]]
TraceCallback = Callable[[TraceEventMessage], Awaitable[None]]

_MESH_PREFIX_RE = re.compile(r"^/mesh(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)
_ANDROID_INTENT_RE = re.compile(
    r"(?:\b(?:droidpilot|android|handphone|smartphone|ponsel)\b"
    r"|\b(?:di|ke|dari|pakai|via|lewat|on|from)\s+hp\b"
    r"|\bhp\b(?=.*\b(?:windows|pc|laptop|notepad|whatsapp|tokopedia|shopee|compare|bandingkan)\b))",
    re.IGNORECASE,
)
_RESEARCH_COMPARE_RE = re.compile(
    r"\b(compare|bandingkan|riset|research|cari\s+harga|cek\s+harga|termurah|terbaik|top\s*pick|"
    r"marketplace|tokopedia|shopee|harga)\b",
    re.IGNORECASE,
)
_COPILOT_GUIDE_RE = re.compile(r"\b(guide|pandu|step[-\s]*by[-\s]*step|arahkan)\b", re.IGNORECASE)
_SKILL_ID_TOKEN_RE = re.compile(r"\bskill[:#](\d+)\b", re.IGNORECASE)
_SPLIT_CONNECTOR_RE = re.compile(
    r"\s*(?:->|→|\blalu\b|\bkemudian\b|\bterus\b|\band\s+then\b|\bthen\b|;)\s*",
    re.IGNORECASE,
)
_TEMPLATE_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_.\-]+)\s*\}\}")
_TOP_PICK_KEYS: tuple[str, ...] = (
    "topPick",
    "top_pick",
    "recommended",
    "bestPick",
    "best_pick",
    "bestOption",
    "best_option",
    "winner",
    "title",
    "item",
    "summary",
)


def is_mesh_command(prompt: str) -> bool:
    """Return True when the prompt explicitly invokes `/mesh` or cross-device Android intent."""
    cleaned = prompt.strip()
    if not cleaned:
        return False
    if _MESH_PREFIX_RE.match(cleaned):
        return True
    return bool(_ANDROID_INTENT_RE.search(cleaned))


class SharedMeshContext(BaseModel):
    """Cross-device shared variables bridged from Android `MESH_ARTIFACT` to Windows execution."""

    correlation_id: str = ""
    android_result: str = ""
    android_top_pick: str = ""
    android_json: str = "{}"
    android_status: str = ""
    android_mode: str = ""
    android_payload: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_artifact(cls, artifact: MeshArtifactPayload) -> SharedMeshContext:
        payload = artifact.parsed_payload()
        top_pick = _extract_top_pick(payload, fallback=artifact.summary)
        raw_json = (artifact.structured_payload_json or "").strip()
        if not raw_json:
            raw_json = json.dumps(payload, ensure_ascii=False)
        return cls(
            correlation_id=artifact.correlation_id,
            android_result=artifact.summary,
            android_top_pick=top_pick,
            android_json=raw_json,
            android_status=artifact.status.value,
            android_mode=artifact.mode.value,
            android_payload=payload,
        )

    def variables(self) -> dict[str, str]:
        """Return safe template substitution map including `android_*` placeholders."""
        mapping: dict[str, str] = {
            "correlation_id": self.correlation_id,
            "android_result": self.android_result,
            "android_top_pick": self.android_top_pick,
            "android_json": self.android_json,
            "android_status": self.android_status,
            "android_mode": self.android_mode,
        }
        for key, value in self.android_payload.items():
            if not isinstance(key, str):
                continue
            if isinstance(value, (str, int, float, bool)):
                rendered = str(value)
                mapping.setdefault(key, rendered)
                mapping.setdefault(f"android_{key}", rendered)
        return mapping

    def render_template(self, template: str) -> str:
        """Substitute `{{android_result}}`, `{{android_top_pick}}`, and `{{android_json}}`."""
        values = self.variables()

        def _replace(match: re.Match[str]) -> str:
            var_name = match.group(1)
            return values.get(var_name, match.group(0))

        return _TEMPLATE_VAR_RE.sub(_replace, template)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "correlation_id": self.correlation_id,
            "android_result": self.android_result,
            "android_top_pick": self.android_top_pick,
            "android_json": self.android_json,
            "android_status": self.android_status,
            "android_mode": self.android_mode,
        }


def _extract_top_pick(payload: dict[str, Any], *, fallback: str = "") -> str:
    for key in _TOP_PICK_KEYS:
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, dict):
            name = str(val.get("name") or val.get("title") or "").strip()
            price = str(val.get("price") or "").strip()
            if name and price:
                return f"{name} ({price})"
            if name:
                return name
    for list_key in ("options", "items", "results"):
        items = payload.get(list_key)
        if isinstance(items, list) and items:
            first = items[0]
            if isinstance(first, dict):
                name = str(first.get("name") or first.get("title") or "").strip()
                price = str(first.get("price") or "").strip()
                if name and price:
                    return f"{name} ({price})"
                if name:
                    return name
            elif isinstance(first, str) and first.strip():
                return first.strip()
    return fallback.strip()


class MeshStepSpec(BaseModel):
    """Single step in a sequential cross-device plan (`android` -> `windows`)."""

    device: Literal["android", "windows"]
    label: str
    action: str
    goal: str
    run_mode: DroidPilotRunMode | None = None
    skill_id: int | None = None
    skill_name: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    status: Literal[
        "pending", "running", "safety_pause", "completed", "cancelled", "failed"
    ] = "pending"
    detail: str = ""


class MeshPlan(BaseModel):
    """Structured cross-device mission plan produced by `parse_mesh_plan`."""

    correlation_id: str = Field(default_factory=lambda: new_id("mesh"))
    original_prompt: str
    android_step: MeshStepSpec
    windows_step: MeshStepSpec | None = None

    @property
    def steps(self) -> list[MeshStepSpec]:
        if self.windows_step is not None:
            return [self.android_step, self.windows_step]
        return [self.android_step]


def parse_mesh_plan(
    prompt: str,
    available_skills: list[DroidPilotSkillSpec] | None = None,
    *,
    mode: AgentMode = AgentMode.AUTO_ACT,
    skill_id: int | None = None,
    skill_name: str = "",
    parameters: dict[str, Any] | None = None,
    windows_prompt: str | None = None,
    correlation_id: str | None = None,
) -> MeshPlan:
    """Decompose a `/mesh` or Android-intent prompt into Android -> SharedContext -> Windows."""
    cleaned = prompt.strip()
    match = _MESH_PREFIX_RE.match(cleaned)
    body = (match.group(1) or "").strip() if match else cleaned

    android_only = False
    if "--android-only" in body.lower():
        android_only = True
        body = re.sub(r"--android-only", "", body, flags=re.IGNORECASE).strip()
    body = re.sub(r"--sim\b", "", body, flags=re.IGNORECASE).strip()

    if not body:
        body = (
            "Compare top SSD NVMe 1TB prices on Android marketplace "
            "-> Open Notepad and write top pick {{android_top_pick}}"
        )

    android_goal = body
    win_template = (windows_prompt or "").strip()

    if not win_template and not android_only:
        parts = _SPLIT_CONNECTOR_RE.split(body, maxsplit=1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            android_goal = parts[0].strip()
            win_template = parts[1].strip()
        else:
            win_template = (
                "Open Notepad and record Android Mesh top pick: {{android_top_pick}} "
                "| Summary: {{android_result}}"
            )

    if win_template and not any(
        marker in win_template
        for marker in ("{{android_result}}", "{{android_top_pick}}", "{{android_json}}")
    ):
        win_template = (
            f"{win_template} — Android Mesh Top Pick: {{{{android_top_pick}}}} "
            f"({{{{android_result}}}})"
        )

    skills = list(available_skills or [])
    resolved_skill_id = skill_id
    resolved_skill_name = skill_name.strip()
    resolved_params = dict(parameters or {})

    if resolved_skill_id is None:
        token_match = _SKILL_ID_TOKEN_RE.search(android_goal)
        if token_match:
            resolved_skill_id = int(token_match.group(1))
            android_goal = _SKILL_ID_TOKEN_RE.sub("", android_goal).strip() or body

    if resolved_skill_id is None and skills:
        goal_lower = android_goal.lower()
        for spec in skills:
            spec_lower = spec.name.lower()
            spaced = spec_lower.replace("_", " ").replace("-", " ")
            if spec_lower in goal_lower or spaced in goal_lower:
                resolved_skill_id = spec.id
                resolved_skill_name = spec.name
                break

    if resolved_skill_id is not None:
        matched_spec = next((s for s in skills if s.id == resolved_skill_id), None)
        if matched_spec is not None and not resolved_skill_name:
            resolved_skill_name = matched_spec.name
        if matched_spec is not None and not resolved_params and matched_spec.parameter_keys:
            first_key = matched_spec.parameter_keys[0]
            resolved_params[first_key] = android_goal
        android_step = MeshStepSpec(
            device="android",
            label=f"Android Skill · {resolved_skill_name or f'#{resolved_skill_id}'}",
            action="RUN_SKILL",
            goal=android_goal,
            skill_id=resolved_skill_id,
            skill_name=resolved_skill_name,
            parameters=resolved_params,
        )
    else:
        if _RESEARCH_COMPARE_RE.search(android_goal):
            run_mode = DroidPilotRunMode.RESEARCH_COMPARE
        elif mode == AgentMode.COPILOT_AR or _COPILOT_GUIDE_RE.search(android_goal):
            run_mode = DroidPilotRunMode.COPILOT_GUIDE
        else:
            run_mode = DroidPilotRunMode.AUTO_ACT
        android_step = MeshStepSpec(
            device="android",
            label=f"Android Mission · {run_mode.value}",
            action="START_MISSION",
            goal=android_goal,
            run_mode=run_mode,
        )

    windows_step: MeshStepSpec | None = None
    if not android_only and win_template:
        windows_step = MeshStepSpec(
            device="windows",
            label="Windows Handoff · Ghost Cursor / UIA",
            action="WINDOWS_ORCHESTRATE",
            goal=win_template,
        )

    return MeshPlan(
        correlation_id=correlation_id or new_id("mesh"),
        original_prompt=prompt,
        android_step=android_step,
        windows_step=windows_step,
    )


@dataclass
class MeshRunResult:
    """Outcome of a complete cross-device `Windows -> Android -> Windows` mesh execution."""

    correlation_id: str
    status: Literal["completed", "cancelled", "failed"]
    summary: str
    android_artifact: MeshArtifactPayload | None = None
    shared_context: SharedMeshContext = field(default_factory=SharedMeshContext)
    windows_summary: RunSummary | None = None
    windows_prompt_rendered: str = ""
    steps: list[MeshStepSpec] = field(default_factory=list)


class MeshCoordinator:
    """Coordinates live DroidPilot Android actions, SharedContext, Windows UIA, and Safety."""

    def __init__(
        self,
        *,
        bridge_client: DroidPilotBridgeClient,
        orchestrator_getter: Callable[[], AgentOrchestrator],
        on_mesh_status: MeshStatusCallback | None = None,
        on_state: StateCallback | None = None,
        on_trace: TraceCallback | None = None,
        artifact_timeout_s: float = 90.0,
    ) -> None:
        self.bridge = bridge_client
        self._orchestrator_getter = orchestrator_getter
        self.on_mesh_status = on_mesh_status
        self.on_state = on_state
        self.on_trace = on_trace
        self.artifact_timeout_s = artifact_timeout_s

        self._mock_server: MockDroidPilotServer | None = None
        self._active = False
        self._active_mode: AgentMode = AgentMode.AUTO_ACT
        self._active_prompt: str = ""
        self._correlation_id: str | None = None
        self._handoff_stage: MeshHandoffStage = "idle"
        self._active_device: Literal["windows", "android"] | None = None
        self._status_text: str = "Android Mesh standby"
        self._steps: list[MeshStepSpec] = []
        self._pending_safety: RemoteSafetyEvent | None = None
        self._last_artifact: MeshArtifactPayload | None = None
        self._shared_context: SharedMeshContext | None = None
        self._last_error: str | None = None
        self._stop_event = asyncio.Event()

        # Wire background callbacks on the bridge client
        self.bridge.on_safety_event = self._handle_remote_safety_event
        self.bridge.on_artifact = self._handle_remote_artifact
        self.bridge.on_disconnect = self._handle_remote_disconnect

    @property
    def is_connected(self) -> bool:
        return self.bridge.is_connected

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def pending_safety(self) -> RemoteSafetyEvent | None:
        return self._pending_safety

    @property
    def shared_context(self) -> SharedMeshContext | None:
        return self._shared_context

    def public_status(self) -> dict[str, Any]:
        """Return safe telemetry snapshot for REST `/api/mesh/status` and WS `mesh_status`."""
        base = self.bridge.public_status()
        pending = self._pending_safety or self.bridge.pending_safety
        artifact = self._last_artifact or self.bridge.last_artifact
        return {
            "type": "mesh_status",
            **base,
            "active": self._active,
            "correlation_id": self._correlation_id,
            "handoff_stage": self._handoff_stage,
            "active_device": self._active_device,
            "status_text": self._status_text,
            "steps": [step.model_dump(mode="json") for step in self._steps],
            "pending_safety": pending.model_dump(mode="json") if pending else None,
            "last_artifact": artifact.model_dump(by_alias=True) if artifact else None,
            "shared_context": (
                self._shared_context.to_public_dict() if self._shared_context else None
            ),
            "last_error": self._last_error or base.get("last_error"),
            "timestamp": utc_now_iso(),
        }

    async def broadcast_status(self) -> None:
        if self.on_mesh_status is not None:
            with contextlib.suppress(Exception):
                await self.on_mesh_status(self.public_status())

    async def _emit_hud_state(
        self,
        *,
        run_id: str,
        mode: AgentMode,
        phase: AgentPhase,
        prompt: str,
        step: int,
        max_steps: int,
        status_text: str,
        active: bool = True,
    ) -> None:
        if self.on_state is None:
            return
        orch = self._orchestrator_getter()
        event = StateEventMessage(
            run_id=run_id,
            active=active,
            mode=mode,
            phase=phase,
            prompt=prompt,
            step=step,
            max_steps=max_steps,
            status_text=status_text,
            highlight=HighlightPayload(visible=False),
            safety_prompt=None,
            metrics=RuntimeMetrics(total_steps=step),
            config=orch.settings.public_summary(),
        )
        await self.on_state(event)

    async def _emit_hud_trace(
        self,
        *,
        run_id: str,
        step: int,
        phase: AgentPhase,
        title: str,
        detail: str,
        source: Literal["system", "local", "llm", "mock", "safety", "user", "skill", "mesh"] = (
            "mesh"
        ),
        verified: bool | None = None,
    ) -> None:
        if self.on_trace is None:
            return
        entry = StepTraceEntry(
            step=step,
            phase=phase,
            title=title,
            detail=detail,
            source=source,
            verified=verified,
        )
        await self.on_trace(TraceEventMessage(run_id=run_id, entry=entry))

    async def _handle_remote_safety_event(self, event: RemoteSafetyEvent) -> None:
        self._pending_safety = event
        self._handoff_stage = "android_safety_pause"
        self._active_device = "android"
        self._status_text = f"Android Safety Gate: {event.action_summary or event.reason}"
        for step in self._steps:
            if step.device == "android" and step.status == "running":
                step.status = "safety_pause"
                step.detail = event.reason
        if self._correlation_id:
            if self._active:
                await self._emit_hud_state(
                    run_id=self._correlation_id,
                    mode=self._active_mode,
                    phase=AgentPhase.SAFETY_PAUSE,
                    prompt=self._active_prompt,
                    step=1,
                    max_steps=max(len(self._steps), 2),
                    status_text=self._status_text,
                    active=True,
                )
            await self._emit_hud_trace(
                run_id=self._correlation_id,
                step=1,
                phase=AgentPhase.SAFETY_PAUSE,
                title=f"Android {event.event_type} ({event.risk_level})",
                detail=event.reason,
                source="safety",
            )
        await self.broadcast_status()

    async def _handle_remote_artifact(self, artifact: MeshArtifactPayload) -> None:
        self._last_artifact = artifact
        self._shared_context = SharedMeshContext.from_artifact(artifact)
        if (
            self._pending_safety is not None
            and (
                not artifact.correlation_id
                or not self._pending_safety.correlation_id
                or self._pending_safety.correlation_id == artifact.correlation_id
            )
        ):
            self._pending_safety = None
        await self.broadcast_status()

    async def _handle_remote_disconnect(self, reason: str) -> None:
        self._pending_safety = None
        if self._active:
            self._handoff_stage = "failed"
            self._active_device = None
            self._last_error = f"DroidPilot disconnected ({reason})."
            self._status_text = self._last_error
        await self.broadcast_status()

    async def connect(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = DEFAULT_DROIDPILOT_PORT,
        token: str | None = None,
        url: str | None = None,
        auto_adb_forward: bool = False,
        remote_port: int | None = None,
        serial: str | None = None,
    ) -> dict[str, Any]:
        """Pair with a live DroidPilot v3.1 server over loopback WebSocket."""
        await self._stop_mock_server()
        self._last_error = None
        await self.bridge.connect(
            host=host,
            port=port,
            token=token,
            url=url,
            auto_ping=True,
            auto_adb_forward=auto_adb_forward,
            remote_port=remote_port,
            serial=serial,
            simulated=False,
        )
        hs = self.bridge.handshake_info
        skill_count = len(self.bridge.available_skills)
        device_label = hs.display_device_model if hs else "Android"
        self._handoff_stage = "idle"
        self._active_device = None
        self._status_text = f"Connected to {device_label} ({skill_count} skills)"
        await self.broadcast_status()
        return self.public_status()

    async def disconnect(self) -> dict[str, Any]:
        """Disconnect from DroidPilot and stop any locally spawned simulation server."""
        await self.bridge.disconnect()
        await self._stop_mock_server()
        self._pending_safety = None
        self._active = False
        self._handoff_stage = "idle"
        self._active_device = None
        self._status_text = "Android Mesh disconnected"
        await self.broadcast_status()
        return self.public_status()

    async def start_simulation(
        self,
        *,
        trigger_safety: bool = False,
        step_delay_s: float = 0.25,
        available_skills: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Launch a real loopback `MockDroidPilotServer` and pair with a 192-bit token."""
        await self.bridge.disconnect()
        await self._stop_mock_server()

        sim_token = generate_mesh_token()
        server = MockDroidPilotServer(
            host="127.0.0.1",
            port=0,
            token=sim_token,
            step_delay_s=step_delay_s,
            require_safety_approval=trigger_safety,
            available_skills=available_skills,
        )
        await server.start()
        self._mock_server = server
        try:
            await self.bridge.connect(
                host=server.host,
                port=server.port,
                token=sim_token,
                auto_ping=True,
                simulated=True,
            )
        except Exception:
            await self._stop_mock_server()
            raise

        self._last_error = None
        self._handoff_stage = "idle"
        self._active_device = None
        self._status_text = (
            f"Simulation Mesh online ({server.device_model} · "
            f"{len(self.bridge.available_skills)} skills)"
        )
        await self.broadcast_status()
        return self.public_status()

    async def _stop_mock_server(self) -> None:
        srv = self._mock_server
        self._mock_server = None
        if srv is not None:
            with contextlib.suppress(Exception):
                await srv.stop()

    async def resolve_remote_safety(
        self,
        decision: Literal["approve", "reject"],
        *,
        confirmation_id: str | None = None,
    ) -> dict[str, Any]:
        """Forward explicit HUD safety decision to DroidPilot (`APPROVE_SAFETY` or `STOP`)."""
        if not self.bridge.is_connected:
            raise ConnectionError("Android Mesh is not connected.")

        pending = self._pending_safety or self.bridge.pending_safety
        corr = pending.correlation_id if pending else (self._correlation_id or "")
        conf = confirmation_id or (pending.confirmation_id if pending else None)

        if decision == "approve":
            await self.bridge.approve_safety(
                correlation_id=corr or None,
                confirmation_id=conf,
                wait_for_ack=True,
            )
            self._pending_safety = None
            if self._active:
                self._handoff_stage = "android_running"
                self._active_device = "android"
                self._status_text = "Android safety approved · resuming remote execution…"
                for step in self._steps:
                    if step.device == "android" and step.status == "safety_pause":
                        step.status = "running"
                        step.detail = "Approved from GhostOS HUD"
                if corr:
                    await self._emit_hud_state(
                        run_id=corr,
                        mode=self._active_mode,
                        phase=AgentPhase.ACTING,
                        prompt=self._active_prompt,
                        step=1,
                        max_steps=max(len(self._steps), 2),
                        status_text=self._status_text,
                        active=True,
                    )
            if corr:
                await self._emit_hud_trace(
                    run_id=corr,
                    step=1,
                    phase=AgentPhase.ACTING,
                    title="Android Safety Approved",
                    detail="Sent APPROVE_SAFETY to DroidPilot from Windows HUD.",
                    source="safety",
                    verified=True,
                )
        else:
            await self.bridge.stop_remote(
                reason="remote_safety_rejected",
                correlation_id=corr or None,
                wait_for_ack=False,
            )
            self._pending_safety = None
            self._handoff_stage = "stopped"
            self._active_device = None
            self._status_text = "Android sensitive action rejected (STOP sent)."
            for step in self._steps:
                if step.device == "android":
                    step.status = "cancelled"
                    step.detail = "Rejected from GhostOS HUD"
            if corr:
                await self._emit_hud_trace(
                    run_id=corr,
                    step=1,
                    phase=AgentPhase.STOPPED,
                    title="Android Safety Rejected",
                    detail="Sent STOP to DroidPilot from Windows HUD.",
                    source="safety",
                    verified=False,
                )

        await self.broadcast_status()
        return {
            "accepted": True,
            "decision": decision,
            "command": "APPROVE_SAFETY" if decision == "approve" else "STOP",
            "status": self.public_status(),
        }

    async def emergency_stop(self, reason: str = "user_hotkey_esc") -> dict[str, Any]:
        """Global `Esc` kill switch: stops Windows execution AND sends instant `STOP` to Android."""
        self._stop_event.set()
        orch = self._orchestrator_getter()
        windows_was_active = orch.emergency_stop(reason)

        android_stop_sent = False
        if self.bridge.is_connected:
            try:
                await asyncio.wait_for(
                    self.bridge.stop_remote(
                        reason=reason,
                        correlation_id=self._correlation_id,
                        wait_for_ack=False,
                    ),
                    timeout=2.0,
                )
                android_stop_sent = True
            except Exception as exc:
                logger.warning("Failed sending remote STOP during Esc kill switch: %s", exc)

        self._pending_safety = None
        if self._active or android_stop_sent:
            self._handoff_stage = "stopped"
            self._active_device = None
            self._status_text = f"Dual-device Emergency Stop ({reason})."
            for step in self._steps:
                if step.status in {"pending", "running", "safety_pause"}:
                    step.status = "cancelled"
                    step.detail = f"Halted ({reason})"
        await self.broadcast_status()
        return {
            "windows_stopped": windows_was_active,
            "android_stop_sent": android_stop_sent,
            "reason": reason,
        }

    async def execute_mesh_mission(
        self,
        prompt: str,
        *,
        mode: AgentMode = AgentMode.AUTO_ACT,
        max_steps: int | None = None,
        skill_id: int | None = None,
        skill_name: str = "",
        parameters: dict[str, Any] | None = None,
        windows_prompt: str | None = None,
        correlation_id: str | None = None,
        artifact_timeout_s: float | None = None,
    ) -> MeshRunResult:
        """Orchestrate `Windows -> Android -> MESH_ARTIFACT -> SharedContext -> Windows`."""
        if not self.bridge.is_connected:
            raise ConnectionError(
                "Android Mesh is offline. Connect to DroidPilot or start Mesh Simulation first."
            )
        if self._active:
            raise RuntimeError("A cross-device Mesh mission is already active.")

        plan = parse_mesh_plan(
            prompt,
            self.bridge.available_skills,
            mode=mode,
            skill_id=skill_id,
            skill_name=skill_name,
            parameters=parameters,
            windows_prompt=windows_prompt,
            correlation_id=correlation_id,
        )
        corr_id = plan.correlation_id
        timeout = artifact_timeout_s if artifact_timeout_s is not None else self.artifact_timeout_s

        self._active = True
        self._active_mode = mode
        self._active_prompt = prompt
        self._stop_event.clear()
        self._correlation_id = corr_id
        self._steps = plan.steps
        self._pending_safety = None
        self._last_error = None
        self._handoff_stage = "windows_dispatch"
        self._active_device = "windows"
        self._status_text = f"Dispatching to Android: {plan.android_step.label}"

        total_phases = len(plan.steps)
        await self.broadcast_status()
        await self._emit_hud_state(
            run_id=corr_id,
            mode=mode,
            phase=AgentPhase.ACTING,
            prompt=prompt,
            step=1,
            max_steps=max(total_phases, 2),
            status_text=self._status_text,
            active=True,
        )
        await self._emit_hud_trace(
            run_id=corr_id,
            step=1,
            phase=AgentPhase.ACTING,
            title=f"Mesh Dispatch → {plan.android_step.label}",
            detail=plan.android_step.goal,
            source="mesh",
        )

        artifact: MeshArtifactPayload | None = None
        shared_ctx = SharedMeshContext(correlation_id=corr_id)
        windows_summary: RunSummary | None = None
        windows_prompt_rendered = ""

        try:
            plan.android_step.status = "running"
            self._handoff_stage = "android_running"
            self._active_device = "android"
            self._status_text = f"Android executing: {plan.android_step.goal[:96]}"
            await self.broadcast_status()

            if plan.android_step.action == "RUN_SKILL" and plan.android_step.skill_id is not None:
                ack = await self.bridge.run_skill(
                    plan.android_step.skill_id,
                    plan.android_step.skill_name,
                    plan.android_step.parameters,
                    correlation_id=corr_id,
                )
            else:
                ack = await self.bridge.start_mission(
                    plan.android_step.goal,
                    plan.android_step.run_mode or DroidPilotRunMode.AUTO_ACT,
                    correlation_id=corr_id,
                )

            if not ack.accepted:
                raise RuntimeError(ack.message or "DroidPilot rejected remote mesh command.")

            # Await MESH_ARTIFACT while remaining immediately interruptible by Global Esc
            artifact_task = asyncio.create_task(
                self.bridge.await_mesh_artifact(corr_id, timeout_s=timeout)
            )
            stop_task = asyncio.create_task(self._stop_event.wait())
            try:
                done, pending = await asyncio.wait(
                    {artifact_task, stop_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for p in pending:
                    p.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await p

                if stop_task in done or self._stop_event.is_set():
                    plan.android_step.status = "cancelled"
                    plan.android_step.detail = "Stopped by Global Esc Kill Switch"
                    self._handoff_stage = "stopped"
                    self._active_device = None
                    self._status_text = "Cross-device Mesh halted by Emergency Stop (Esc)."
                    await self._emit_hud_state(
                        run_id=corr_id,
                        mode=mode,
                        phase=AgentPhase.STOPPED,
                        prompt=prompt,
                        step=1,
                        max_steps=max(total_phases, 2),
                        status_text=self._status_text,
                        active=False,
                    )
                    return MeshRunResult(
                        correlation_id=corr_id,
                        status="cancelled",
                        summary=self._status_text,
                        shared_context=shared_ctx,
                        steps=plan.steps,
                    )

                artifact = artifact_task.result()
            finally:
                if not artifact_task.done():
                    artifact_task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await artifact_task
                if not stop_task.done():
                    stop_task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await stop_task

            shared_ctx = SharedMeshContext.from_artifact(artifact)
            self._shared_context = shared_ctx
            self._last_artifact = artifact

            if artifact.status == DroidPilotArtifactStatus.CANCELLED:
                plan.android_step.status = "cancelled"
                plan.android_step.detail = artifact.summary
                self._handoff_stage = "stopped"
                self._active_device = None
                self._status_text = artifact.summary or "Android mission cancelled."
                await self._emit_hud_trace(
                    run_id=corr_id,
                    step=1,
                    phase=AgentPhase.STOPPED,
                    title="Android MESH_ARTIFACT · CANCELLED",
                    detail=self._status_text,
                    source="mesh",
                    verified=False,
                )
                await self._emit_hud_state(
                    run_id=corr_id,
                    mode=mode,
                    phase=AgentPhase.STOPPED,
                    prompt=prompt,
                    step=1,
                    max_steps=max(total_phases, 2),
                    status_text=self._status_text,
                    active=False,
                )
                return MeshRunResult(
                    correlation_id=corr_id,
                    status="cancelled",
                    summary=self._status_text,
                    android_artifact=artifact,
                    shared_context=shared_ctx,
                    steps=plan.steps,
                )

            if artifact.status == DroidPilotArtifactStatus.FAILED:
                plan.android_step.status = "failed"
                plan.android_step.detail = artifact.summary
                self._handoff_stage = "failed"
                self._active_device = None
                self._last_error = artifact.summary or "Android mission failed."
                self._status_text = self._last_error
                await self._emit_hud_trace(
                    run_id=corr_id,
                    step=1,
                    phase=AgentPhase.ERROR,
                    title="Android MESH_ARTIFACT · FAILED",
                    detail=self._status_text,
                    source="mesh",
                    verified=False,
                )
                await self._emit_hud_state(
                    run_id=corr_id,
                    mode=mode,
                    phase=AgentPhase.ERROR,
                    prompt=prompt,
                    step=1,
                    max_steps=max(total_phases, 2),
                    status_text=self._status_text,
                    active=False,
                )
                return MeshRunResult(
                    correlation_id=corr_id,
                    status="failed",
                    summary=self._status_text,
                    android_artifact=artifact,
                    shared_context=shared_ctx,
                    steps=plan.steps,
                )

            # Android step succeeded -> populate SharedContext & hand off to Windows
            plan.android_step.status = "completed"
            plan.android_step.detail = artifact.summary
            await self._emit_hud_trace(
                run_id=corr_id,
                step=1,
                phase=AgentPhase.VERIFYING,
                title=f"Android MESH_ARTIFACT · {artifact.mode.value}",
                detail=artifact.summary,
                source="mesh",
                verified=True,
            )

            if plan.windows_step is None:
                self._handoff_stage = "completed"
                self._active_device = None
                self._status_text = artifact.summary or "Android Mesh step completed."
                await self._emit_hud_state(
                    run_id=corr_id,
                    mode=mode,
                    phase=AgentPhase.COMPLETED,
                    prompt=prompt,
                    step=1,
                    max_steps=1,
                    status_text=self._status_text,
                    active=False,
                )
                return MeshRunResult(
                    correlation_id=corr_id,
                    status="completed",
                    summary=self._status_text,
                    android_artifact=artifact,
                    shared_context=shared_ctx,
                    steps=plan.steps,
                )

            windows_prompt_rendered = shared_ctx.render_template(plan.windows_step.goal)
            plan.windows_step.goal = windows_prompt_rendered
            plan.windows_step.status = "running"
            self._handoff_stage = "handoff_to_windows"
            self._active_device = "windows"
            self._status_text = (
                f"Handoff Android → Windows · {shared_ctx.android_top_pick[:84]}"
            )
            await self.broadcast_status()
            await self._emit_hud_trace(
                run_id=corr_id,
                step=2,
                phase=AgentPhase.ACTING,
                title="Handoff Android → Windows",
                detail=windows_prompt_rendered[:240],
                source="mesh",
            )

            self._handoff_stage = "windows_running"
            await self.broadcast_status()

            orch = self._orchestrator_getter()
            windows_summary = await orch.run(
                windows_prompt_rendered,
                mode=mode,
                max_steps=max_steps,
            )

            if windows_summary.final_phase == AgentPhase.STOPPED or self._stop_event.is_set():
                plan.windows_step.status = "cancelled"
                plan.windows_step.detail = windows_summary.status_text
                self._handoff_stage = "stopped"
                self._active_device = None
                self._status_text = "Cross-device Mesh stopped during Windows execution."
                return MeshRunResult(
                    correlation_id=corr_id,
                    status="cancelled",
                    summary=self._status_text,
                    android_artifact=artifact,
                    shared_context=shared_ctx,
                    windows_summary=windows_summary,
                    windows_prompt_rendered=windows_prompt_rendered,
                    steps=plan.steps,
                )

            if windows_summary.final_phase == AgentPhase.ERROR:
                plan.windows_step.status = "failed"
                plan.windows_step.detail = windows_summary.status_text
                self._handoff_stage = "failed"
                self._active_device = None
                self._last_error = windows_summary.status_text
                self._status_text = windows_summary.status_text
                return MeshRunResult(
                    correlation_id=corr_id,
                    status="failed",
                    summary=windows_summary.status_text,
                    android_artifact=artifact,
                    shared_context=shared_ctx,
                    windows_summary=windows_summary,
                    windows_prompt_rendered=windows_prompt_rendered,
                    steps=plan.steps,
                )

            plan.windows_step.status = "completed"
            plan.windows_step.detail = windows_summary.status_text
            self._handoff_stage = "completed"
            self._active_device = None
            self._status_text = (
                f"Mesh complete · Android → Windows ({shared_ctx.android_top_pick[:72]})"
            )
            return MeshRunResult(
                correlation_id=corr_id,
                status="completed",
                summary=self._status_text,
                android_artifact=artifact,
                shared_context=shared_ctx,
                windows_summary=windows_summary,
                windows_prompt_rendered=windows_prompt_rendered,
                steps=plan.steps,
            )

        except Exception as exc:
            self._handoff_stage = "failed"
            self._active_device = None
            self._last_error = str(exc)
            self._status_text = f"Mesh error: {exc}"
            for step in plan.steps:
                if step.status == "running":
                    step.status = "failed"
                    step.detail = str(exc)
            await self._emit_hud_state(
                run_id=corr_id,
                mode=mode,
                phase=AgentPhase.ERROR,
                prompt=prompt,
                step=1,
                max_steps=max(total_phases, 2),
                status_text=self._status_text,
                active=False,
            )
            return MeshRunResult(
                correlation_id=corr_id,
                status="failed",
                summary=self._status_text,
                android_artifact=artifact,
                shared_context=shared_ctx,
                windows_summary=windows_summary,
                windows_prompt_rendered=windows_prompt_rendered,
                steps=plan.steps,
            )
        finally:
            self._active = False
            self._pending_safety = None
            await self.broadcast_status()
