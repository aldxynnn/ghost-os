"""Unit tests for v2.0.0 default Ollama 127.0.0.1, diagnostics, voice replan, & session store."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from ghost_os.api.server import GhostRuntime, create_app
from ghost_os.config import DEFAULT_PROVIDER_BASE_URLS, GhostSettings
from ghost_os.executor.action_executor import ActionExecutor, DryRunInputBackend
from ghost_os.history import SessionHistoryStore, SessionRecord, SessionStepSnapshot
from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.observer.uia_observer import MockObserver
from ghost_os.orchestrator.agent_orchestrator import AgentOrchestrator
from ghost_os.planner.base import PlanRequest, PlanResult
from ghost_os.planner.llm_planner import LLMPlanner
from ghost_os.planner.mock_planner import MockPlanner
from ghost_os.planner.ollama_discovery import (
    DEFAULT_OLLAMA_ROOT,
)
from ghost_os.planner.ollama_discovery import (
    test_ollama_connection as run_ollama_check,
)
from ghost_os.safety.safety_guard import SafetyApprovalRegistry, SafetyGuard
from ghost_os.schemas import (
    ActionType,
    AgentMode,
    AgentPhase,
    PlannedAction,
    Rect,
    StateEventMessage,
)
from ghost_os.skills import SkillDefinition, SkillStep


def _tags_payload() -> dict[str, object]:
    return {
        "models": [
            {
                "name": "qwen3:8b",
                "size": 5_000_000_000,
                "modified_at": "2026-12-06T08:00:00Z",
                "details": {"family": "qwen3", "parameter_size": "8B"},
            },
            {
                "name": "nomic-embed-text:latest",
                "size": 274_000_000,
                "modified_at": "2026-12-01T08:00:00Z",
                "details": {"family": "nomic-bert", "parameter_size": "137M"},
            },
        ]
    }


def test_default_ollama_base_url_uses_ipv4_127_0_0_1() -> None:
    """Prevents Windows IPv6 ::1 localhost connection failures."""
    assert DEFAULT_OLLAMA_ROOT == "http://127.0.0.1:11434"
    assert DEFAULT_PROVIDER_BASE_URLS["ollama"] == "http://127.0.0.1:11434/v1"

    settings = GhostSettings(provider="ollama")
    assert settings.resolved_base_url == "http://127.0.0.1:11434/v1"
    assert "localhost" not in settings.resolved_base_url

    planner = LLMPlanner(provider="ollama")
    assert planner.base_url == "http://127.0.0.1:11434/v1"
    assert planner.endpoint_url == "http://127.0.0.1:11434/v1/chat/completions"


async def test_ollama_connection_diagnostics_distinguish_failure_modes() -> None:
    # 1. Invalid URL
    bad = await run_ollama_check("ftp://invalid")
    assert bad.ok is False
    assert bad.diagnostic_code == "invalid_url"

    # 2. Ollama daemon not running (IPv4)
    async def refused(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    offline_ipv4 = await run_ollama_check(
        "http://127.0.0.1:11434/v1", transport=httpx.MockTransport(refused)
    )
    assert offline_ipv4.ok is False
    assert offline_ipv4.diagnostic_code == "connection_refused"
    assert offline_ipv4.ipv6_warning is False
    assert "ollama serve" in (offline_ipv4.hint or "").lower()

    # 3. Ollama daemon not running with `localhost` triggers IPv6 ::1 warning
    offline_lh = await run_ollama_check(
        "http://localhost:11434/v1", transport=httpx.MockTransport(refused)
    )
    assert offline_lh.diagnostic_code == "connection_refused"
    assert offline_lh.ipv6_warning is True
    assert "127.0.0.1" in (offline_lh.hint or "")

    # 4. Timeout
    async def timed_out(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out")

    to_res = await run_ollama_check(
        "http://127.0.0.1:11434/v1", transport=httpx.MockTransport(timed_out)
    )
    assert to_res.ok is False
    assert to_res.diagnostic_code == "timeout"

    # 5. HTTP error
    async def http_500(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    err_res = await run_ollama_check(
        "http://127.0.0.1:11434/v1", transport=httpx.MockTransport(http_500)
    )
    assert err_res.diagnostic_code == "http_error"

    # 6. No chat models installed
    async def empty_models(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": []})

    empty_res = await run_ollama_check(
        "http://127.0.0.1:11434/v1",
        model="qwen3:8b",
        transport=httpx.MockTransport(empty_models),
    )
    assert empty_res.ok is False
    assert empty_res.diagnostic_code == "no_models_installed"
    assert "ollama pull qwen3:8b" in (empty_res.hint or "")

    # 7. Model not pulled vs installed
    async def ok_tags(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_tags_payload())

    missing_res = await run_ollama_check(
        "http://127.0.0.1:11434/v1",
        model="llama3.3:70b",
        transport=httpx.MockTransport(ok_tags),
    )
    assert missing_res.ok is False
    assert missing_res.diagnostic_code == "model_not_pulled"
    assert missing_res.recommended == "qwen3:8b"
    assert "ollama pull llama3.3:70b" in (missing_res.hint or "")

    # 8. Embedding-only model selected
    embed_res = await run_ollama_check(
        "http://127.0.0.1:11434/v1",
        model="nomic-embed-text:latest",
        transport=httpx.MockTransport(ok_tags),
    )
    assert embed_res.ok is False
    assert embed_res.diagnostic_code == "model_is_embedding"

    # 9. Valid installed model
    good_res = await run_ollama_check(
        "http://127.0.0.1:11434/v1",
        model="qwen3:8b",
        transport=httpx.MockTransport(ok_tags),
    )
    assert good_res.ok is True
    assert good_res.diagnostic_code == "ok"
    assert good_res.latency_ms is not None and good_res.latency_ms >= 0
    assert good_res.root_url == "http://127.0.0.1:11434"


def test_api_post_ollama_test_endpoint(tmp_path: Path) -> None:
    async def ok_tags(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "127.0.0.1"
        return httpx.Response(200, json=_tags_payload())

    rt = GhostRuntime(
        settings=GhostSettings(
            provider="ollama",
            skills_dir=str(tmp_path / "skills"),
            history_dir=str(tmp_path / "history"),
        ),
        http_transport=httpx.MockTransport(ok_tags),
    )
    client = TestClient(create_app(rt))

    ok = client.post("/api/ollama/test", json={"model": "qwen3:8b"})
    assert ok.status_code == 200
    assert ok.json()["ok"] is True
    assert ok.json()["root_url"] == "http://127.0.0.1:11434"

    missing = client.post("/api/ollama/test", json={"model": "mistral:latest"})
    assert missing.status_code == 200
    assert missing.json()["ok"] is False
    assert missing.json()["diagnostic_code"] == "model_not_pulled"


class _RecordingPlanner:
    """Stub planner that records every PlanRequest to verify mid-flight replan adaptation."""

    def __init__(self) -> None:
        self.requests: list[PlanRequest] = []

    async def plan(self, request: PlanRequest) -> PlanResult:
        self.requests.append(request)
        if "draft-v2" in request.prompt.lower():
            return PlanResult(
                action=PlannedAction(
                    action=ActionType.DONE,
                    instruction="Adapted immediately to draft-v2 voice directive.",
                    source="mock",
                ),
                model="stub",
            )
        return PlanResult(
            action=PlannedAction(
                action=ActionType.CLICK,
                target_label="Text Editor",
                target_rect=Rect(left=200, top=200, right=500, bottom=320),
                instruction="Click editor",
                source="mock",
            ),
            model="stub",
        )


async def test_voice_replan_steers_active_copilot_session_without_restart(
    mock_settings: GhostSettings,
) -> None:
    planner = _RecordingPlanner()
    approvals = SafetyApprovalRegistry()
    orch_ref: list[AgentOrchestrator] = []
    replan_sent = False
    run_ids: set[str] = set()

    async def on_state(ev: StateEventMessage) -> None:
        nonlocal replan_sent
        if ev.run_id:
            run_ids.add(ev.run_id)
        if ev.phase == AgentPhase.GUIDING and not replan_sent:
            replan_sent = True
            accepted = orch_ref[0].request_replan(
                "Simpan sebagai draft-v2 saja", source="voice"
            )
            assert accepted is True

    orch = AgentOrchestrator(
        settings=mock_settings,
        observer=MockObserver(),
        serializer=CompactSerializer(),
        executor=ActionExecutor(
            backend=DryRunInputBackend(), approval_registry=approvals, dry_run=True
        ),
        planner=planner,
        safety_guard=SafetyGuard(approval_registry=approvals),
        on_state=on_state,
    )
    orch_ref.append(orch)

    # Idle replan is rejected cleanly
    assert orch.request_replan("Too early") is False

    summary = await orch.run(
        "Guide me to edit original draft",
        mode=AgentMode.COPILOT_AR,
        max_steps=6,
    )

    # Same run_id throughout — NO restart occurred
    assert len(run_ids) == 1
    assert summary.final_phase == AgentPhase.COMPLETED
    assert summary.replan_prompts == ["Simpan sebagai draft-v2 saja"]
    assert len(planner.requests) == 2
    assert "draft-v2" in planner.requests[1].prompt.lower()
    assert "voice" in planner.requests[1].last_feedback.lower()
    assert any(
        entry.source == "user" and "Voice Interrupt" in entry.title
        for entry in summary.trace
    )


async def test_voice_replan_interrupts_safety_pause_and_exits_skill_replay(
    mock_settings: GhostSettings,
) -> None:
    planner = _RecordingPlanner()
    approvals = SafetyApprovalRegistry()
    backend = DryRunInputBackend()
    orch_ref: list[AgentOrchestrator] = []

    async def on_state(ev: StateEventMessage) -> None:
        if ev.phase == AgentPhase.SAFETY_PAUSE:
            # Instead of approve/reject, user speaks a mid-flight replan command
            assert orch_ref[0].request_replan("Batal hapus, buat draft-v2", source="voice") is True

    orch = AgentOrchestrator(
        settings=mock_settings,
        observer=MockObserver(),
        serializer=CompactSerializer(),
        executor=ActionExecutor(backend=backend, approval_registry=approvals, dry_run=True),
        planner=planner,
        safety_guard=SafetyGuard(approval_registry=approvals),
        on_state=on_state,
    )
    orch_ref.append(orch)

    risky_skill = SkillDefinition(
        slug="risky-flow",
        name="Risky Flow",
        steps=[
            SkillStep(
                index=1,
                action=ActionType.CLICK,
                target_label="Delete Permanently",
                fallback_rect=Rect(left=780, top=700, right=940, bottom=734),
            )
        ],
    )
    summary = await orch.run("/risky-flow", mode=AgentMode.AUTO_ACT, skill=risky_skill)
    assert summary.final_phase == AgentPhase.COMPLETED
    assert backend.events == []  # Dangerous action was never executed
    assert len(summary.replan_prompts) == 1
    assert len(planner.requests) == 1  # Exited skill replay cleanly into live planner


def test_ws_and_rest_replan_protocol_validation_and_active_interrupt(tmp_path: Path) -> None:
    planner = _RecordingPlanner()
    rt = GhostRuntime(
        settings=GhostSettings(
            provider="mock",
            step_delay_ms=0,
            dry_run=True,
            skills_dir=str(tmp_path / "skills"),
            history_dir=str(tmp_path / "history"),
        ),
        planner=planner,
    )
    client = TestClient(create_app(rt))

    # REST returns 409 when idle
    assert client.post("/api/replan", json={"instruction": "Pivot now"}).status_code == 409

    with client.websocket_connect("/ws/hud") as ws:
        _ = ws.receive_json()  # initial IDLE

        # Whitespace instruction fails Pydantic validation
        ws.send_json({"type": "replan_task", "instruction": "   ", "source": "voice"})
        err_val = ws.receive_json()
        assert err_val["type"] == "error"
        assert err_val["code"] == "invalid_ws_payload"

        # Valid instruction when idle yields no_active_run
        ws.send_json({"type": "replan_task", "instruction": "Switch target", "source": "voice"})
        err_idle = ws.receive_json()
        assert err_idle["type"] == "error"
        assert err_idle["code"] == "no_active_run"

        # Start COPILOT_AR run, wait for GUIDING, send mid-flight voice replan over WS
        ws.send_json({"type": "start_task", "prompt": "Open editor", "mode": "COPILOT_AR"})
        sent_replan = False
        final_msg = None
        for _ in range(40):
            msg = ws.receive_json()
            if msg["type"] == "state_update" and msg["phase"] == "GUIDING" and not sent_replan:
                sent_replan = True
                ws.send_json(
                    {
                        "type": "replan_task",
                        "instruction": "Ganti ke draft-v2 sekarang",
                        "source": "voice",
                    }
                )
            elif (
                msg["type"] == "state_update"
                and sent_replan
                and msg["active"] is False
                and msg["phase"] == "COMPLETED"
            ):
                final_msg = msg
                break
        assert sent_replan is True
        assert final_msg is not None
        assert final_msg["replan_count"] == 1


def test_session_history_store_persistence_and_max_pruning(tmp_path: Path) -> None:
    hist_dir = tmp_path / "history"
    store = SessionHistoryStore(hist_dir, max_sessions=2)
    for idx in range(3):
        rec = SessionRecord(
            run_id=f"run_000{idx}",
            prompt=f"Task {idx}",
            started_at=f"2026-12-08T00:00:0{idx}+00:00",
            ended_at=f"2026-12-08T00:00:1{idx}+00:00",
            steps_executed=idx + 1,
            timeline=[
                SessionStepSnapshot(
                    index=0,
                    step=1,
                    phase=AgentPhase.COMPLETED,
                    title=f"Done {idx}",
                )
            ],
        )
        store.save(rec)

    # Pruned down to 2 newest records on memory + disk
    reloaded = SessionHistoryStore(hist_dir, max_sessions=5)
    ids = [s.run_id for s in reloaded.list_summaries()]
    assert ids == ["run_0002", "run_0001"]
    assert reloaded.get("run_0000") is None

    assert reloaded.delete("run_0001") is True
    assert reloaded.clear() == 1
    assert reloaded.list_summaries() == []

    # Rejects unused asyncio helper warnings / smoke check MockPlanner v2 text
    assert asyncio.iscoroutinefunction(MockPlanner().plan)
