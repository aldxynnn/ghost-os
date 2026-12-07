"""Local-only FastAPI + WebSocket server exposing `/ws/hud`, `/ws/bridge`, and REST status."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import logging
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, SecretStr, TypeAdapter, ValidationError

from ghost_os import __version__
from ghost_os.bridge.droidpilot_bridge import (
    BRIDGE_PROTOCOL_VERSION,
    BridgeErrorMessage,
    DroidPilotBridgeRouter,
    parse_bridge_message,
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
from ghost_os.logging_utils import register_runtime_secret
from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.observer.uia_observer import ObserverProtocol, create_default_observer
from ghost_os.orchestrator.agent_orchestrator import AgentOrchestrator
from ghost_os.planner.base import PlannerProtocol
from ghost_os.planner.llm_planner import LLMPlanner
from ghost_os.planner.mock_planner import DEMO_SCENARIOS, MockPlanner
from ghost_os.planner.ollama_discovery import OllamaDiscovery, discover_ollama_models
from ghost_os.safety.safety_guard import SafetyApprovalRegistry, SafetyGuard
from ghost_os.schemas import (
    CopilotAdvanceMessage,
    EmergencyStopMessage,
    ErrorEventMessage,
    HudInboundMessage,
    PingMessage,
    PongEventMessage,
    RequestStateMessage,
    SafetyResponseMessage,
    StartTaskMessage,
    StateEventMessage,
    TraceEventMessage,
    UpdateConfigMessage,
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


class GhostRuntime:
    """Owns the active orchestrator, WebSocket hub, DroidPilot bridge, and hot-swappable config."""

    def __init__(
        self,
        settings: GhostSettings | None = None,
        *,
        observer: ObserverProtocol | None = None,
        planner: PlannerProtocol | None = None,
        executor: ActionExecutor | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None,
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
        self.bridge = DroidPilotBridgeRouter(
            shared_token=(
                self.settings.bridge_shared_token.get_secret_value()
                if self.settings.bridge_shared_token
                else None
            )
        )
        self.orchestrator = self._build_orchestrator()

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
                if self.orchestrator.is_active:
                    await ws.send_json(
                        ErrorEventMessage(
                            code="agent_busy",
                            message="An agent run is already active. Press Esc to stop it first.",
                        ).model_dump(mode="json")
                    )
                    return
                self._active_task = asyncio.create_task(
                    self.orchestrator.run(
                        msg.prompt,
                        mode=msg.mode,
                        max_steps=msg.max_steps,
                    )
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
                self.orchestrator.emergency_stop(msg.reason)
                await self.broadcast_state(self.orchestrator.current_state)

    async def shutdown(self) -> None:
        self.orchestrator.emergency_stop("server_shutdown")
        if self._active_task is not None and not self._active_task.done():
            self._active_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._active_task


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
        allow_methods=["GET", "POST", "PATCH"],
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
        rt.orchestrator.emergency_stop("sidecar_shutdown")
        if rt.request_shutdown is not None:
            asyncio.get_running_loop().call_later(0.15, rt.request_shutdown)
        return {"status": "shutting_down"}

    @app.get("/api/scenarios")
    async def get_scenarios() -> dict[str, Any]:
        return {"scenarios": DEMO_SCENARIOS}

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
