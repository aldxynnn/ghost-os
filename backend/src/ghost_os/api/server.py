"""Local-only FastAPI + WebSocket server exposing `/ws/hud`, `/ws/bridge`, and REST status."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import logging
from collections.abc import Callable
from typing import Any, Literal

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, SecretStr, TypeAdapter, ValidationError

from ghost_os import __version__
from ghost_os.bridge.droidpilot_bridge import (
    BRIDGE_PROTOCOL_VERSION,
    DEFAULT_DROIDPILOT_PORT,
    MESH_PROTOCOL_VERSION,
    BridgeErrorMessage,
    DroidPilotBridgeClient,
    DroidPilotBridgeRouter,
    parse_bridge_message,
    setup_adb_forward,
)
from ghost_os.config import (
    DEFAULT_PROVIDER_BASE_URLS,
    DEFAULT_PROVIDER_MODELS,
    MOCK_MODEL_ID,
    GhostSettings,
    ProviderName,
    validate_loopback_host,
)
from ghost_os.executor.action_executor import ActionExecutor
from ghost_os.history import SessionHistoryStore, SessionRecord
from ghost_os.logging_utils import register_runtime_secret
from ghost_os.mesh.mesh_coordinator import MeshCoordinator, is_mesh_command
from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.observer.uia_observer import ObserverProtocol, create_default_observer
from ghost_os.orchestrator.agent_orchestrator import AgentOrchestrator
from ghost_os.planner.base import PlannerProtocol
from ghost_os.planner.llm_planner import LLMPlanner
from ghost_os.planner.mock_planner import DEMO_SCENARIOS, MockPlanner
from ghost_os.planner.ollama_discovery import (
    OllamaConnectionCheck,
    OllamaDiscovery,
    discover_ollama_models,
    test_ollama_connection,
)
from ghost_os.safety.safety_guard import SafetyApprovalRegistry, SafetyGuard
from ghost_os.schemas import (
    ActionType,
    AgentMode,
    CopilotAdvanceMessage,
    EmergencyStopMessage,
    ErrorEventMessage,
    HudInboundMessage,
    MeshSafetyResponseMessage,
    PingMessage,
    PongEventMessage,
    Rect,
    ReplanTaskMessage,
    RequestStateMessage,
    SafetyResponseMessage,
    StartTaskMessage,
    StateEventMessage,
    TraceEventMessage,
    UpdateConfigMessage,
)
from ghost_os.skills import (
    SkillDefinition,
    SkillRecorder,
    SkillStep,
    SkillStorage,
    UIASelector,
    parse_skill_command,
    slugify_skill_name,
)

logger = logging.getLogger(__name__)

_HUD_INBOUND_ADAPTER: TypeAdapter[HudInboundMessage] = TypeAdapter(HudInboundMessage)

_ALLOWED_LOCAL_ORIGINS: list[str] = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8765",
    "http://localhost:8765",
    "app://.",
    "null",
]


class ConfigPatchRequest(BaseModel):
    """REST payload for updating runtime planner settings (never returns plaintext key)."""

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


class OllamaTestRequest(BaseModel):
    """REST payload for probing and diagnosing a local Ollama connection."""

    base_url: str | None = Field(default=None, max_length=512)
    model: str | None = Field(default=None, max_length=128)


class SkillRecordStartRequest(BaseModel):
    """Start a Semantic Skill recording session."""

    name: str = Field(min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=64)
    description: str = Field(default="", max_length=400)
    tags: list[str] = Field(default_factory=list, max_length=12)
    watch_os: bool = False


class SkillRecordStepRequest(BaseModel):
    """Append a manual or UIA-captured step to the active recording session."""

    action: ActionType = ActionType.CLICK
    target_label: str = Field(default="", max_length=200)
    target_ref: str | None = Field(default=None, max_length=16)
    selector: UIASelector | None = None
    fallback_rect: Rect | None = None
    fallback_point: tuple[int, int] | None = None
    text: str | None = Field(default=None, max_length=4000)
    keys: list[str] = Field(default_factory=list, max_length=6)
    scroll_delta: int = Field(default=0, ge=-2400, le=2400)
    app_name: str | None = Field(default=None, max_length=256)
    app_args: list[str] = Field(default_factory=list, max_length=16)
    window_title: str | None = Field(default=None, max_length=256)
    wait_ms: int = Field(default=250, ge=0, le=15000)
    instruction: str = Field(default="", max_length=320)
    capture_focused: bool = False


class SkillRecordStopRequest(BaseModel):
    """Finish recording and optionally save the skill JSON."""

    save: bool = True


class SkillUpsertRequest(BaseModel):
    """Create or replace a Semantic Skill JSON definition."""

    name: str = Field(min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=64)
    description: str = Field(default="", max_length=400)
    tags: list[str] = Field(default_factory=list, max_length=12)
    steps: list[SkillStep] = Field(min_length=1, max_length=100)
    source_prompt: str = Field(default="", max_length=500)


class SkillFromSessionRequest(BaseModel):
    """Convert an archived Time-Travel session into a reusable Semantic Skill."""

    name: str = Field(min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=64)
    description: str = Field(default="", max_length=400)
    tags: list[str] = Field(default_factory=list, max_length=12)


class ReplanRestRequest(BaseModel):
    """REST fallback for triggering a mid-flight voice/text replan."""

    instruction: str = Field(min_length=1, max_length=2000)
    source: Literal["voice", "text"] = "voice"


class MeshAdbForwardRequest(BaseModel):
    """REST payload for configuring `adb forward tcp:<port> tcp:<remote_port>`."""

    port: int = Field(default=DEFAULT_DROIDPILOT_PORT, ge=1024, le=65535)
    remote_port: int | None = Field(default=None, ge=1024, le=65535)
    serial: str | None = Field(default=None, max_length=128)


class MeshConnectRequest(BaseModel):
    """REST payload for pairing GhostOS with DroidPilot v3.1 over loopback WebSocket."""

    host: str = Field(default="127.0.0.1", max_length=64)
    port: int = Field(default=DEFAULT_DROIDPILOT_PORT, ge=1, le=65535)
    token: str | None = Field(default=None, max_length=512)
    auto_adb_forward: bool = False
    remote_port: int | None = Field(default=None, ge=1024, le=65535)
    serial: str | None = Field(default=None, max_length=128)


class MeshRunRequest(BaseModel):
    """REST payload for executing a cross-device Windows <-> Android Mesh mission."""

    prompt: str = Field(min_length=1, max_length=2000)
    mode: AgentMode = AgentMode.AUTO_ACT
    max_steps: int | None = Field(default=None, ge=1, le=50)
    skill_id: int | None = Field(default=None, ge=0)
    skill_name: str = Field(default="", max_length=160)
    parameters: dict[str, Any] = Field(default_factory=dict)
    windows_prompt: str | None = Field(default=None, max_length=2000)
    simulate: bool = False
    wait: bool = False


class MeshSimulateRequest(BaseModel):
    """REST payload for running a deterministic loopback DroidPilot Mesh simulation."""

    prompt: str = Field(
        default=(
            "/mesh Compare top NVMe SSD 1TB prices on Android marketplace "
            "-> Open Notepad and record Android Mesh top pick: {{android_top_pick}}"
        ),
        max_length=2000,
    )
    mode: AgentMode = AgentMode.AUTO_ACT
    trigger_safety: bool = False
    connect_only: bool = False
    step_delay_s: float = Field(default=0.25, ge=0.0, le=5.0)
    wait: bool = False


class MeshSafetyRequest(BaseModel):
    """REST payload for mirroring remote Android Safety Gate approval/cancel from HUD."""

    decision: Literal["approve", "reject"]
    confirmation_id: str | None = Field(default=None, max_length=64)


class MeshStopRequest(BaseModel):
    """REST payload for dual-device Emergency Stop."""

    reason: str = Field(default="api_mesh_stop", max_length=120)


class GhostRuntime:
    """Owns the active orchestrator, WebSocket hub, skills, history, and hot-swappable config."""

    def __init__(
        self,
        settings: GhostSettings | None = None,
        *,
        observer: ObserverProtocol | None = None,
        planner: PlannerProtocol | None = None,
        executor: ActionExecutor | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None,
        skill_storage: SkillStorage | None = None,
        history_store: SessionHistoryStore | None = None,
    ) -> None:
        self.settings = settings or GhostSettings()
        # Re-assert strict loopback bind invariant
        self.settings.host = validate_loopback_host(self.settings.host)
        register_runtime_secret(self.settings.get_api_key_plain())

        self._hud_clients: set[WebSocket] = set()
        self._bridge_sockets: dict[str, WebSocket] = {}
        self._active_task: asyncio.Task[Any] | None = None
        self._custom_observer = observer
        self._custom_planner = planner
        self._custom_executor = executor
        self._http_transport = http_transport
        self.request_shutdown: Callable[[], None] | None = None
        self.last_ollama_discovery: OllamaDiscovery | None = None

        self.approvals = SafetyApprovalRegistry()
        self.safety_guard = SafetyGuard(approval_registry=self.approvals)
        self.serializer = CompactSerializer(
            max_depth=self.settings.uia_max_depth,
            max_nodes=self.settings.uia_max_nodes,
        )
        self.skill_storage = skill_storage or SkillStorage(self.settings.skills_dir)
        self.skill_recorder = SkillRecorder(
            self.skill_storage,
            observer_factory=self._build_observer,
            serializer=self.serializer,
        )
        self.history_store = history_store or SessionHistoryStore(self.settings.history_dir)
        self.bridge = DroidPilotBridgeRouter(
            shared_token=(
                self.settings.bridge_shared_token.get_secret_value()
                if self.settings.bridge_shared_token
                else None
            )
        )
        self.orchestrator = self._build_orchestrator()
        self.mesh_client = DroidPilotBridgeClient(
            host="127.0.0.1",
            port=DEFAULT_DROIDPILOT_PORT,
            token=(
                self.settings.bridge_shared_token.get_secret_value()
                if self.settings.bridge_shared_token
                else None
            ),
        )
        self.mesh = MeshCoordinator(
            bridge_client=self.mesh_client,
            orchestrator_getter=lambda: self.orchestrator,
            on_mesh_status=self.broadcast_json,
            on_state=self.broadcast_state,
            on_trace=self.broadcast_trace,
        )

    def _build_planner(self) -> PlannerProtocol:
        if self._custom_planner is not None:
            return self._custom_planner
        if self.settings.provider == "mock":
            return MockPlanner(simulated_latency_ms=350)
        return LLMPlanner(
            provider=self.settings.provider,
            base_url=self.settings.resolved_base_url,
            model=self.settings.resolved_model,
            api_key=self.settings.get_api_key_plain(),
        )

    def _build_observer(self) -> ObserverProtocol:
        if self._custom_observer is not None:
            return self._custom_observer
        return create_default_observer(
            max_depth=self.settings.uia_max_depth,
            use_mock=(self.settings.provider == "mock"),
        )

    def _build_executor(self) -> ActionExecutor:
        if self._custom_executor is not None:
            return self._custom_executor
        return ActionExecutor(
            approval_registry=self.approvals,
            dry_run=self.settings.dry_run or (self.settings.provider == "mock"),
        )

    def _build_orchestrator(self) -> AgentOrchestrator:
        return AgentOrchestrator(
            settings=self.settings,
            observer=self._build_observer(),
            serializer=self.serializer,
            executor=self._build_executor(),
            planner=self._build_planner(),
            safety_guard=self.safety_guard,
            on_state=self.broadcast_state,
            on_trace=self.broadcast_trace,
            on_session_complete=self._on_session_complete,
            skill_recorder=self.skill_recorder,
        )

    async def _on_session_complete(self, record: SessionRecord) -> None:
        self.history_store.save(record)
        if record.skill_slug:
            self.skill_storage.record_run(record.skill_slug)

    async def test_ollama(
        self, base_url: str | None = None, model: str | None = None
    ) -> OllamaConnectionCheck:
        """Run a full diagnostic check against a local Ollama daemon."""
        target = base_url
        if target is None or not target.strip():
            target = (
                self.settings.resolved_base_url
                if self.settings.provider == "ollama"
                else DEFAULT_PROVIDER_BASE_URLS["ollama"]
            )
        target_model = (model or "").strip() or None
        if target_model == MOCK_MODEL_ID:
            target_model = None
        return await test_ollama_connection(
            target, model=target_model, transport=self._http_transport
        )

    async def broadcast_json(self, payload: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for ws in list(self._hud_clients):
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self._hud_clients.discard(ws)

    async def broadcast_state(self, event: StateEventMessage) -> None:
        await self.broadcast_json(event.model_dump(mode="json"))

    async def broadcast_trace(self, event: TraceEventMessage) -> None:
        await self.broadcast_json(event.model_dump(mode="json"))

    async def register_hud(self, ws: WebSocket) -> None:
        await ws.accept()
        self._hud_clients.add(ws)
        await ws.send_json(self.orchestrator.current_state.model_dump(mode="json"))

    def unregister_hud(self, ws: WebSocket) -> None:
        self._hud_clients.discard(ws)

    async def discover_ollama(
        self, base_url: str | None = None, preferred: str | None = None
    ) -> OllamaDiscovery:
        """Probe the local Ollama daemon (`/api/tags`) and cache the latest result."""
        target = base_url
        if target is None:
            target = (
                self.settings.resolved_base_url
                if self.settings.provider == "ollama"
                else DEFAULT_PROVIDER_BASE_URLS["ollama"]
            )
        discovery = await discover_ollama_models(
            target, preferred=preferred, transport=self._http_transport
        )
        self.last_ollama_discovery = discovery
        return discovery

    async def reconcile_ollama_model(self) -> OllamaDiscovery | None:
        """Ensure the Ollama provider always targets an installed local model.

        Keeps an explicitly selected model when it is installed; otherwise auto-selects the
        best local chat model. The offline mock model id is never used for Ollama.
        """
        if self.settings.provider != "ollama":
            return None
        current = self.settings.model.strip()
        if current == MOCK_MODEL_ID:
            current = ""
        discovery = await self.discover_ollama(preferred=current or None)
        if discovery.available and discovery.recommended:
            if not current or not discovery.has_model(current):
                self.settings.model = discovery.recommended
        elif not current:
            self.settings.model = DEFAULT_PROVIDER_MODELS["ollama"]
        else:
            self.settings.model = current
        return discovery

    def _rebuild_if_idle(self) -> None:
        if not self.orchestrator.is_active:
            self._custom_planner = None
            self.orchestrator = self._build_orchestrator()

    async def apply_config_update(
        self, patch: ConfigPatchRequest | UpdateConfigMessage
    ) -> dict[str, Any]:
        """Update settings safely without exposing or logging API keys."""
        if patch.provider is not None and patch.provider != self.settings.provider:
            self.settings.provider = patch.provider
            if patch.base_url is None:
                self.settings.base_url = DEFAULT_PROVIDER_BASE_URLS[patch.provider]
            if patch.model is None:
                self.settings.model = ""

        if patch.base_url is not None:
            self.settings.base_url = patch.base_url.strip()
        if patch.model is not None and patch.model.strip():
            candidate = patch.model.strip()
            # Never let the offline mock model id leak into a real provider
            if self.settings.provider == "mock" or candidate != MOCK_MODEL_ID:
                self.settings.model = candidate
            else:
                self.settings.model = ""

        if patch.clear_api_key:
            self.settings.api_key = None
        elif patch.api_key is not None and patch.api_key.strip():
            raw_key = patch.api_key.strip()
            register_runtime_secret(raw_key)
            self.settings.api_key = SecretStr(raw_key)

        if patch.max_steps is not None:
            self.settings.max_steps = patch.max_steps
        if patch.step_delay_ms is not None:
            self.settings.step_delay_ms = patch.step_delay_ms
        if patch.enable_vision_fallback is not None:
            self.settings.enable_vision_fallback = patch.enable_vision_fallback
        if patch.enable_local_popup_interceptor is not None:
            self.settings.enable_local_popup_interceptor = patch.enable_local_popup_interceptor
        if patch.enable_start_state_normalizer is not None:
            self.settings.enable_start_state_normalizer = patch.enable_start_state_normalizer
        if patch.dry_run is not None:
            self.settings.dry_run = patch.dry_run

        if self.settings.provider == "ollama":
            await self.reconcile_ollama_model()

        self._rebuild_if_idle()

        logger.info(
            "Updated runtime config (provider=%s, model=%s, has_api_key=%s, dry_run=%s)",
            self.settings.provider,
            self.settings.resolved_model,
            self.settings.has_api_key,
            self.settings.dry_run,
        )
        return self.settings.public_summary()

    async def handle_hud_message(self, ws: WebSocket, raw_data: Any) -> None:
        try:
            msg = _HUD_INBOUND_ADAPTER.validate_python(raw_data)
        except ValidationError as exc:
            first_msg = exc.errors()[0].get("msg", "invalid")
            err = ErrorEventMessage(
                code="invalid_ws_payload",
                message=f"WebSocket payload validation failed: {first_msg}",
            )
            await ws.send_json(err.model_dump(mode="json"))
            return

        match msg:
            case PingMessage():
                await ws.send_json(PongEventMessage(ts=msg.ts).model_dump(mode="json"))

            case RequestStateMessage():
                await ws.send_json(self.orchestrator.current_state.model_dump(mode="json"))

            case UpdateConfigMessage():
                if self.orchestrator.is_active:
                    await ws.send_json(
                        ErrorEventMessage(
                            code="agent_busy",
                            message="Stop the active agent run before switching settings.",
                        ).model_dump(mode="json")
                    )
                    return
                await self.apply_config_update(msg)
                await self.broadcast_state(self.orchestrator.current_state)

            case StartTaskMessage():
                if self.orchestrator.is_active or self.mesh.is_active:
                    await ws.send_json(
                        ErrorEventMessage(
                            code="agent_busy",
                            message="An agent run is already active. Press Esc to stop it first.",
                        ).model_dump(mode="json")
                    )
                    return

                if is_mesh_command(msg.prompt):
                    if not self.mesh.is_connected:
                        if "--sim" in msg.prompt.lower():
                            await self.mesh.start_simulation()
                        else:
                            await ws.send_json(
                                ErrorEventMessage(
                                    code="mesh_offline",
                                    message=(
                                        "Android Mesh offline. Buka panel Android Mesh untuk "
                                        "Auto ADB Forward & Connect, atau klik Run Mesh Simulation."
                                    ),
                                ).model_dump(mode="json")
                            )
                            return

                    self._active_task = asyncio.create_task(
                        self.mesh.execute_mesh_mission(
                            msg.prompt,
                            mode=msg.mode,
                            max_steps=msg.max_steps,
                        )
                    )
                    return

                parsed_skill = parse_skill_command(msg.prompt)
                resolved_skill: SkillDefinition | None = None
                skill_args = ""
                if parsed_skill is not None:
                    slug, skill_args = parsed_skill
                    resolved_skill = self.skill_storage.get_skill(slug)
                    if resolved_skill is None:
                        available = [f"/{s.slug}" for s in self.skill_storage.list_skills()[:6]]
                        hint = (
                            f" Tersedia: {', '.join(available)}."
                            if available
                            else " Rekam skill baru di panel Skills."
                        )
                        await ws.send_json(
                            ErrorEventMessage(
                                code="skill_not_found",
                                message=f"Skill '/{slug}' tidak ditemukan.{hint}",
                            ).model_dump(mode="json")
                        )
                        return

                self._active_task = asyncio.create_task(
                    self.orchestrator.run(
                        msg.prompt,
                        mode=msg.mode,
                        max_steps=msg.max_steps,
                        skill=resolved_skill,
                        skill_args=skill_args,
                    )
                )

            case ReplanTaskMessage():
                accepted = self.orchestrator.request_replan(
                    msg.instruction, source=msg.source
                )
                if not accepted:
                    await ws.send_json(
                        ErrorEventMessage(
                            code="no_active_run",
                            message="Tidak ada sesi aktif untuk di-replan. Mulai task dulu.",
                        ).model_dump(mode="json")
                    )

            case SafetyResponseMessage():
                accepted = self.orchestrator.submit_safety_decision(
                    msg.confirmation_id, msg.decision
                )
                if not accepted:
                    await ws.send_json(
                        ErrorEventMessage(
                            code="stale_confirmation_id",
                            message="No matching Safety Pause confirmation is pending.",
                        ).model_dump(mode="json")
                    )

            case MeshSafetyResponseMessage():
                try:
                    await self.mesh.resolve_remote_safety(
                        msg.decision, confirmation_id=msg.confirmation_id
                    )
                except ConnectionError as exc:
                    await ws.send_json(
                        ErrorEventMessage(
                            code="mesh_offline",
                            message=str(exc),
                        ).model_dump(mode="json")
                    )

            case CopilotAdvanceMessage():
                accepted = self.orchestrator.advance_copilot(msg.action)
                if not accepted:
                    await ws.send_json(
                        ErrorEventMessage(
                            code="copilot_not_waiting",
                            message="No active Co-Pilot AR guidance step to advance.",
                        ).model_dump(mode="json")
                    )

            case EmergencyStopMessage():
                await self.emergency_stop(msg.reason)
                await self.broadcast_state(self.orchestrator.current_state)

    async def emergency_stop(self, reason: str = "user_hotkey_esc") -> dict[str, Any]:
        """Dual-device kill switch: halts Windows execution and sends STOP to DroidPilot."""
        return await self.mesh.emergency_stop(reason)

    async def shutdown(self) -> None:
        self.skill_recorder.cancel()
        await self.emergency_stop("server_shutdown")
        if self._active_task is not None and not self._active_task.done():
            self._active_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._active_task
        await self.mesh.disconnect()


def create_app(runtime: GhostRuntime | None = None) -> FastAPI:
    """Create the local-only FastAPI application."""
    rt = runtime or GhostRuntime()

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        if rt.settings.provider == "ollama":
            try:
                await rt.reconcile_ollama_model()
                rt._rebuild_if_idle()
            except Exception as exc:  # pragma: no cover - defensive startup guard
                logger.warning("Ollama auto-detect at startup failed: %s", exc)
        yield
        await rt.shutdown()

    app = FastAPI(
        title="GhostOS Local Runtime",
        version=__version__,
        description="Local-only (127.0.0.1) FastAPI & WebSocket runtime for GhostOS.",
        lifespan=lifespan,
    )
    app.state.runtime = rt

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_ALLOWED_LOCAL_ORIGINS,
        allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$",
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Ghost-Sidecar-Token"],
    )

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "host": rt.settings.host,
            "provider": rt.settings.provider,
            "model": rt.settings.resolved_model,
            "active": rt.orchestrator.is_active,
            "phase": rt.orchestrator.current_state.phase.value,
            "bridge_protocol": BRIDGE_PROTOCOL_VERSION,
            "bridge_devices": len(rt.bridge.connected_devices),
            "mesh_protocol": MESH_PROTOCOL_VERSION,
            "mesh_connected": rt.mesh.is_connected,
        }

    @app.get("/api/config")
    async def get_config() -> dict[str, Any]:
        return {
            "config": rt.settings.public_summary(),
            "defaults": {
                "base_urls": DEFAULT_PROVIDER_BASE_URLS,
                "models": DEFAULT_PROVIDER_MODELS,
            },
        }

    @app.patch("/api/config")
    async def patch_config(body: ConfigPatchRequest) -> dict[str, Any]:
        if rt.orchestrator.is_active:
            raise HTTPException(
                status_code=409,
                detail="Cannot modify configuration while an agent task is running.",
            )
        summary = await rt.apply_config_update(body)
        await rt.broadcast_state(rt.orchestrator.current_state)
        return {"config": summary}

    @app.get("/api/ollama/models")
    async def get_ollama_models(
        base_url: str | None = Query(default=None, max_length=512),
        preferred: str | None = Query(default=None, max_length=128),
    ) -> dict[str, Any]:
        discovery = await rt.discover_ollama(base_url=base_url, preferred=preferred)
        return discovery.to_dict()

    @app.post("/api/ollama/test")
    async def post_ollama_test(body: OllamaTestRequest) -> dict[str, Any]:
        report = await rt.test_ollama(base_url=body.base_url, model=body.model)
        return report.to_dict()

    @app.post("/api/replan")
    async def post_replan(body: ReplanRestRequest) -> dict[str, Any]:
        cleaned = body.instruction.strip()
        if not cleaned:
            raise HTTPException(status_code=422, detail="Instruction must not be empty.")
        accepted = rt.orchestrator.request_replan(cleaned, source=body.source)
        if not accepted:
            raise HTTPException(
                status_code=409,
                detail="No active agent session to replan.",
            )
        return {
            "accepted": True,
            "run_id": rt.orchestrator.current_state.run_id,
            "instruction": cleaned,
            "source": body.source,
        }

    # ── Semantic Skills Recorder & Repository ────────────────────────────────
    @app.get("/api/skills")
    async def list_skills() -> dict[str, Any]:
        return {
            "skills": [s.model_dump(mode="json") for s in rt.skill_storage.list_skills()],
            "recording": rt.skill_recorder.status().model_dump(mode="json"),
            "storage_dir": str(rt.skill_storage.base_dir),
        }

    @app.get("/api/skills/record/status")
    async def get_skill_record_status() -> dict[str, Any]:
        return {"recording": rt.skill_recorder.status().model_dump(mode="json")}

    @app.post("/api/skills/record/start")
    async def start_skill_recording(body: SkillRecordStartRequest) -> dict[str, Any]:
        try:
            status = rt.skill_recorder.start(
                body.name,
                slug=body.slug,
                description=body.description,
                tags=body.tags,
                watch_os=body.watch_os,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"recording": status.model_dump(mode="json")}

    @app.post("/api/skills/record/step")
    async def record_skill_step(body: SkillRecordStepRequest) -> dict[str, Any]:
        if not rt.skill_recorder.is_recording:
            raise HTTPException(status_code=409, detail="No active skill recording session.")
        try:
            if body.capture_focused:
                step = await asyncio.to_thread(
                    rt.skill_recorder.capture_focused_element,
                    rt.orchestrator.observer,
                    action=body.action,
                    text=body.text,
                )
            else:
                snapshot = await asyncio.to_thread(rt.orchestrator.observer.capture)
                compact = rt.serializer.serialize(snapshot)
                step = rt.skill_recorder.record_manual_step(
                    action=body.action,
                    target_label=body.target_label,
                    target_ref=body.target_ref,
                    selector=body.selector,
                    fallback_rect=body.fallback_rect,
                    fallback_point=body.fallback_point,
                    text=body.text,
                    keys=body.keys,
                    scroll_delta=body.scroll_delta,
                    app_name=body.app_name,
                    app_args=body.app_args,
                    window_title=body.window_title,
                    wait_ms=body.wait_ms,
                    instruction=body.instruction,
                    state=compact,
                )
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "step": step.model_dump(mode="json"),
            "recording": rt.skill_recorder.status().model_dump(mode="json"),
        }

    @app.post("/api/skills/record/undo")
    async def undo_skill_step() -> dict[str, Any]:
        return {"recording": rt.skill_recorder.undo_last_step().model_dump(mode="json")}

    @app.post("/api/skills/record/stop")
    async def stop_skill_recording(body: SkillRecordStopRequest) -> dict[str, Any]:
        try:
            saved = rt.skill_recorder.stop(save=body.save)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "saved": saved is not None,
            "skill": saved.model_dump(mode="json") if saved else None,
            "recording": rt.skill_recorder.status().model_dump(mode="json"),
        }

    @app.post("/api/skills/from-session/{run_id}")
    async def create_skill_from_session(
        run_id: str, body: SkillFromSessionRequest
    ) -> dict[str, Any]:
        record = rt.history_store.get(run_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Session '{run_id}' not found.")
        if not record.recorded_skill_steps:
            raise HTTPException(
                status_code=422,
                detail="Session contains no executable actions to convert into a skill.",
            )
        try:
            saved = rt.skill_recorder.save_from_steps(
                name=body.name,
                slug=body.slug,
                description=body.description or f"Saved from: {record.prompt[:180]}",
                tags=body.tags or ["session"],
                steps=record.recorded_skill_steps,
                source_prompt=record.prompt,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"skill": saved.model_dump(mode="json")}

    @app.post("/api/skills")
    async def upsert_skill(body: SkillUpsertRequest) -> dict[str, Any]:
        try:
            slug = slugify_skill_name(body.slug or body.name)
            skill = SkillDefinition(
                slug=slug,
                name=body.name.strip(),
                description=body.description.strip(),
                tags=body.tags,
                steps=body.steps,
                source_prompt=body.source_prompt,
            )
            saved = rt.skill_storage.save_skill(skill)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"skill": saved.model_dump(mode="json")}

    @app.get("/api/skills/{slug}")
    async def get_skill_detail(slug: str) -> dict[str, Any]:
        skill = rt.skill_storage.get_skill(slug)
        if skill is None:
            raise HTTPException(status_code=404, detail=f"Skill '{slug}' not found.")
        return {"skill": skill.model_dump(mode="json")}

    @app.delete("/api/skills/{slug}")
    async def delete_skill(slug: str) -> dict[str, Any]:
        deleted = rt.skill_storage.delete_skill(slug)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Skill '{slug}' not found.")
        return {"deleted": True, "slug": slug.lower()}

    # ── Time-Travel Replay Session History ───────────────────────────────────
    @app.get("/api/sessions")
    async def list_sessions(limit: int = Query(default=25, ge=1, le=100)) -> dict[str, Any]:
        return {
            "sessions": [s.model_dump(mode="json") for s in rt.history_store.list_summaries(limit)],
            "storage_dir": str(rt.history_store.base_dir),
        }

    @app.post("/api/sessions/clear")
    async def clear_sessions() -> dict[str, Any]:
        removed = rt.history_store.clear()
        return {"cleared": removed}

    @app.get("/api/sessions/{run_id}")
    async def get_session_detail(run_id: str) -> dict[str, Any]:
        record = rt.history_store.get(run_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Session '{run_id}' not found.")
        return {"session": record.model_dump(mode="json")}

    @app.delete("/api/sessions/{run_id}")
    async def delete_session(run_id: str) -> dict[str, Any]:
        deleted = rt.history_store.delete(run_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Session '{run_id}' not found.")
        return {"deleted": True, "run_id": run_id}

    @app.post("/api/internal/shutdown")
    async def internal_shutdown(
        x_ghost_sidecar_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        expected = (
            rt.settings.sidecar_token.get_secret_value() if rt.settings.sidecar_token else None
        )
        if not expected:
            raise HTTPException(status_code=404, detail="Not found")
        if not x_ghost_sidecar_token or not hmac.compare_digest(x_ghost_sidecar_token, expected):
            raise HTTPException(status_code=403, detail="Invalid sidecar token")
        await rt.emergency_stop("sidecar_shutdown")
        if rt.request_shutdown is not None:
            asyncio.get_running_loop().call_later(0.15, rt.request_shutdown)
        return {"status": "shutting_down"}

    @app.get("/api/scenarios")
    async def get_scenarios() -> dict[str, Any]:
        return {"scenarios": DEMO_SCENARIOS}

    # ── Cross-Device Autonomous AI Mesh (GhostOS <-> DroidPilot v3.1) ────────
    @app.get("/api/mesh/status")
    async def get_mesh_status() -> dict[str, Any]:
        return rt.mesh.public_status()

    @app.get("/api/mesh/skills")
    async def get_mesh_skills() -> dict[str, Any]:
        status = rt.mesh.public_status()
        return {
            "connected": status["connected"],
            "simulated": status["simulated"],
            "protocol_version": status["protocol_version"],
            "device_model": status["device_model"],
            "skills": status["available_skills"],
        }

    @app.post("/api/mesh/adb-forward")
    async def post_mesh_adb_forward(body: MeshAdbForwardRequest) -> dict[str, Any]:
        try:
            res = await setup_adb_forward(
                port=body.port,
                remote_port=body.remote_port,
                serial=body.serial,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return res.model_dump(mode="json")

    @app.post("/api/mesh/connect")
    async def post_mesh_connect(body: MeshConnectRequest) -> dict[str, Any]:
        try:
            status = await rt.mesh.connect(
                host=body.host,
                port=body.port,
                token=body.token,
                auto_adb_forward=body.auto_adb_forward,
                remote_port=body.remote_port,
                serial=body.serial,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ConnectionError, PermissionError, TimeoutError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"connected": True, "status": status}

    @app.post("/api/mesh/disconnect")
    async def post_mesh_disconnect() -> dict[str, Any]:
        status = await rt.mesh.disconnect()
        return {"connected": False, "status": status}

    @app.post("/api/mesh/run")
    async def post_mesh_run(body: MeshRunRequest) -> dict[str, Any]:
        if rt.orchestrator.is_active or rt.mesh.is_active:
            raise HTTPException(
                status_code=409,
                detail="An agent or cross-device Mesh session is already active.",
            )
        if not rt.mesh.is_connected:
            if body.simulate:
                await rt.mesh.start_simulation()
            else:
                raise HTTPException(
                    status_code=409,
                    detail="Android Mesh is offline. Connect to DroidPilot or enable simulate.",
                )

        coro = rt.mesh.execute_mesh_mission(
            body.prompt,
            mode=body.mode,
            max_steps=body.max_steps,
            skill_id=body.skill_id,
            skill_name=body.skill_name,
            parameters=body.parameters,
            windows_prompt=body.windows_prompt,
        )
        if body.wait:
            result = await coro
            return {
                "accepted": True,
                "correlation_id": result.correlation_id,
                "status": result.status,
                "summary": result.summary,
                "shared_context": result.shared_context.to_public_dict(),
                "windows_prompt_rendered": result.windows_prompt_rendered,
                "mesh": rt.mesh.public_status(),
            }

        rt._active_task = asyncio.create_task(coro)
        return {
            "accepted": True,
            "mesh": rt.mesh.public_status(),
        }

    @app.post("/api/mesh/simulate")
    async def post_mesh_simulate(body: MeshSimulateRequest) -> dict[str, Any]:
        if rt.orchestrator.is_active or rt.mesh.is_active:
            raise HTTPException(
                status_code=409,
                detail="Stop the active session before starting a Mesh simulation.",
            )
        status = await rt.mesh.start_simulation(
            trigger_safety=body.trigger_safety,
            step_delay_s=body.step_delay_s,
        )
        if body.connect_only:
            return {"accepted": True, "simulated": True, "mesh": status}

        coro = rt.mesh.execute_mesh_mission(body.prompt, mode=body.mode)
        if body.wait:
            result = await coro
            return {
                "accepted": True,
                "simulated": True,
                "correlation_id": result.correlation_id,
                "status": result.status,
                "summary": result.summary,
                "shared_context": result.shared_context.to_public_dict(),
                "mesh": rt.mesh.public_status(),
            }

        rt._active_task = asyncio.create_task(coro)
        return {
            "accepted": True,
            "simulated": True,
            "mesh": rt.mesh.public_status(),
        }

    @app.post("/api/mesh/safety")
    async def post_mesh_safety(body: MeshSafetyRequest) -> dict[str, Any]:
        try:
            return await rt.mesh.resolve_remote_safety(
                body.decision,
                confirmation_id=body.confirmation_id,
            )
        except ConnectionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/mesh/stop")
    async def post_mesh_stop(body: MeshStopRequest | None = None) -> dict[str, Any]:
        reason = body.reason if body is not None else "api_mesh_stop"
        result = await rt.emergency_stop(reason)
        await rt.broadcast_state(rt.orchestrator.current_state)
        return result

    @app.get("/api/bridge/devices")
    async def get_bridge_devices() -> dict[str, Any]:
        return {
            "protocol_version": BRIDGE_PROTOCOL_VERSION,
            "host_device_id": rt.bridge.host_device_id,
            "devices": [d.model_dump(mode="json") for d in rt.bridge.connected_devices],
            "tasks": [t.model_dump(mode="json") for t in rt.bridge.list_tasks()],
        }

    @app.websocket("/ws/hud")
    async def ws_hud(ws: WebSocket) -> None:
        await rt.register_hud(ws)
        try:
            while True:
                raw = await ws.receive_json()
                await rt.handle_hud_message(ws, raw)
        except WebSocketDisconnect:
            pass
        except ValueError:
            with contextlib.suppress(Exception):
                await ws.send_json(
                    ErrorEventMessage(
                        code="invalid_json",
                        message="Incoming frame must be valid JSON.",
                    ).model_dump(mode="json")
                )
        finally:
            rt.unregister_hud(ws)

    @app.websocket("/ws/bridge")
    async def ws_bridge(ws: WebSocket) -> None:
        await ws.accept()
        bound_device_id: str | None = None
        try:
            while True:
                raw = await ws.receive_json()
                try:
                    envelope = parse_bridge_message(raw)
                except ValidationError as exc:
                    first_err = exc.errors()[0].get("msg", "invalid")
                    err = BridgeErrorMessage(
                        code="invalid_bridge_frame",
                        message=f"Schema validation error: {first_err}",
                    )
                    await ws.send_json(err.model_dump(mode="json"))
                    continue

                reply = rt.bridge.handle_message(envelope)
                if (
                    envelope.type == "bridge_handshake"
                    and reply
                    and getattr(reply, "accepted", False)
                ):
                    bound_device_id = envelope.device.device_id
                    rt._bridge_sockets[bound_device_id] = ws

                if reply is not None:
                    await ws.send_json(reply.model_dump(mode="json"))

                # Forward dispatched sub-tasks to target peer socket if connected
                if envelope.type == "sub_task_dispatch":
                    target_ws = rt._bridge_sockets.get(envelope.target_device_id)
                    if target_ws is not None and target_ws is not ws:
                        with contextlib.suppress(Exception):
                            await target_ws.send_json(envelope.model_dump(mode="json"))
        except WebSocketDisconnect:
            pass
        finally:
            if bound_device_id is not None:
                rt._bridge_sockets.pop(bound_device_id, None)
                rt.bridge.unregister_device(bound_device_id)

    return app
