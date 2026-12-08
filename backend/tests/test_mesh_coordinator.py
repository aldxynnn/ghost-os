"""End-to-end tests for MeshCoordinator, SharedContext, Global Esc Kill Switch & Safety Mirror."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi.testclient import TestClient

from ghost_os.api.server import GhostRuntime, create_app
from ghost_os.bridge.droidpilot_bridge import (
    DroidPilotArtifactMode,
    DroidPilotArtifactStatus,
    DroidPilotBridgeClient,
    MockDroidPilotServer,
    generate_mesh_token,
)
from ghost_os.config import GhostSettings
from ghost_os.executor.action_executor import ActionExecutor, DryRunInputBackend
from ghost_os.mesh.mesh_coordinator import (
    MeshCoordinator,
    SharedMeshContext,
    is_mesh_command,
    parse_mesh_plan,
)
from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.observer.uia_observer import MockObserver
from ghost_os.orchestrator.agent_orchestrator import AgentOrchestrator
from ghost_os.planner.mock_planner import MockPlanner
from ghost_os.safety.safety_guard import SafetyApprovalRegistry, SafetyGuard
from ghost_os.schemas import AgentMode, AgentPhase


def _build_local_orchestrator() -> tuple[AgentOrchestrator, DryRunInputBackend]:
    settings = GhostSettings(
        host="127.0.0.1",
        provider="mock",
        step_delay_ms=0,
        dry_run=True,
        enable_local_popup_interceptor=True,
        enable_start_state_normalizer=True,
    )
    backend = DryRunInputBackend()
    approvals = SafetyApprovalRegistry()
    orch = AgentOrchestrator(
        settings=settings,
        observer=MockObserver(),
        serializer=CompactSerializer(),
        executor=ActionExecutor(backend=backend, approval_registry=approvals, dry_run=True),
        planner=MockPlanner(simulated_latency_ms=0),
        safety_guard=SafetyGuard(approval_registry=approvals),
    )
    return orch, backend


def test_mesh_intent_detection_and_plan_decomposition() -> None:
    assert is_mesh_command("/mesh Bandingkan harga SSD di Android lalu tulis di Notepad") is True
    assert is_mesh_command("Bandingkan harga SSD di Android lalu catat di Notepad Windows") is True
    assert is_mesh_command("Cek WhatsApp di HP lalu tulis ringkasan di Windows") is True
    assert is_mesh_command("Jalankan DroidPilot skill compare_marketplace_prices") is True

    # Normal Windows-only commands must NOT trigger cross-device mesh routing
    assert is_mesh_command("Open Notepad and write GhostOS v2.0 release notes") is False
    assert is_mesh_command("Delete permanently all old drafts in Notepad") is False
    assert is_mesh_command("/daily-standup") is False

    plan = parse_mesh_plan(
        "/mesh Bandingkan harga SSD 1TB di Android lalu catat {{android_top_pick}} di Notepad"
    )
    assert plan.android_step.device == "android"
    assert plan.android_step.action == "START_MISSION"
    assert plan.android_step.run_mode is not None
    assert plan.android_step.run_mode.value == "RESEARCH_COMPARE"
    assert plan.windows_step is not None
    assert plan.windows_step.device == "windows"
    assert "{{android_top_pick}}" in plan.windows_step.goal


async def test_full_cross_device_flow_research_compare_to_windows_execution() -> None:
    """Windows -> Android (RESEARCH_COMPARE) -> MESH_ARTIFACT -> SharedContext -> Windows UIA."""
    token = generate_mesh_token()
    orch, dry_backend = _build_local_orchestrator()
    mesh_events: list[dict[str, Any]] = []

    async def _capture_mesh(ev: dict[str, Any]) -> None:
        mesh_events.append(ev)

    async with MockDroidPilotServer(token=token, step_delay_s=0.02) as server:
        client = DroidPilotBridgeClient(host="127.0.0.1", port=server.port, token=token)
        coord = MeshCoordinator(
            bridge_client=client,
            orchestrator_getter=lambda: orch,
            on_mesh_status=_capture_mesh,
        )
        try:
            await coord.connect(host="127.0.0.1", port=server.port, token=token)

            result = await coord.execute_mesh_mission(
                "/mesh Compare NVMe SSD 1TB prices on Android "
                "-> Open Notepad and write Android Mesh top pick: {{android_top_pick}} "
                "| Raw: {{android_result}} | JSON: {{android_json}}",
                mode=AgentMode.AUTO_ACT,
            )

            assert result.status == "completed"
            assert result.android_artifact is not None
            assert result.android_artifact.mode == DroidPilotArtifactMode.RESEARCH_COMPARE
            assert result.android_artifact.status == DroidPilotArtifactStatus.SUCCESS

            # SharedContext rendered all 3 required placeholders
            assert "Samsung 990 PRO" in result.shared_context.android_top_pick
            assert "Samsung 990 PRO" in result.shared_context.android_result
            assert "Tokopedia Official" in result.shared_context.android_json
            assert "{{android_top_pick}}" not in result.windows_prompt_rendered
            assert "{{android_result}}" not in result.windows_prompt_rendered
            assert "{{android_json}}" not in result.windows_prompt_rendered
            assert "Samsung 990 PRO" in result.windows_prompt_rendered

            # Windows orchestrator actually executed and typed Android's result into Notepad
            assert result.windows_summary is not None
            assert result.windows_summary.final_phase == AgentPhase.COMPLETED
            typed_events = [e for e in dry_backend.events if e.get("op") == "type_text"]
            assert typed_events
            assert "Samsung 990 PRO" in str(typed_events[0].get("text", ""))

            # Handoff transitions emitted to HUD
            stages = [ev["handoff_stage"] for ev in mesh_events]
            assert "windows_dispatch" in stages
            assert "android_running" in stages
            assert "handoff_to_windows" in stages
            assert "windows_running" in stages
            assert stages[-1] == "completed"
        finally:
            await coord.disconnect()


async def test_full_cross_device_flow_run_skill_42_to_windows() -> None:
    """Windows -> Android (RUN_SKILL #42) -> MESH_ARTIFACT -> SharedContext -> Windows."""
    token = generate_mesh_token()
    orch, _ = _build_local_orchestrator()

    async with MockDroidPilotServer(token=token, step_delay_s=0.02) as server:
        client = DroidPilotBridgeClient(host="127.0.0.1", port=server.port, token=token)
        coord = MeshCoordinator(bridge_client=client, orchestrator_getter=lambda: orch)
        try:
            await coord.connect(host="127.0.0.1", port=server.port, token=token)
            result = await coord.execute_mesh_mission(
                "/mesh compare_marketplace_prices SSD NVMe 1TB "
                "-> Open Notepad and save {{android_top_pick}}",
                mode=AgentMode.AUTO_ACT,
            )
            assert result.status == "completed"
            assert result.android_artifact is not None
            assert result.android_artifact.mode == DroidPilotArtifactMode.SKILL_REPLAY
            assert result.windows_summary is not None
            assert result.windows_summary.final_phase == AgentPhase.COMPLETED

            run_skill_msgs = [m for m in server.received_messages if m.get("type") == "RUN_SKILL"]
            assert len(run_skill_msgs) == 1
            assert run_skill_msgs[0]["skillId"] == 42
            assert run_skill_msgs[0]["skillName"] == "compare_marketplace_prices"
        finally:
            await coord.disconnect()


async def test_global_esc_kill_switch_stops_android_and_windows_simultaneously() -> None:
    """Pressing Esc halts Windows orchestrator AND dispatches instant STOP to DroidPilot."""
    token = generate_mesh_token()
    orch, _ = _build_local_orchestrator()

    async with MockDroidPilotServer(token=token, step_delay_s=5.0) as server:
        client = DroidPilotBridgeClient(host="127.0.0.1", port=server.port, token=token)
        coord = MeshCoordinator(bridge_client=client, orchestrator_getter=lambda: orch)
        try:
            await coord.connect(host="127.0.0.1", port=server.port, token=token)

            mission_task = asyncio.create_task(
                coord.execute_mesh_mission(
                    "/mesh Compare long-running prices on Android -> Open Notepad"
                )
            )
            # Wait until Android job is actively running
            for _ in range(40):
                if coord.public_status()["handoff_stage"] == "android_running":
                    break
                await asyncio.sleep(0.02)

            stop_report = await coord.emergency_stop("global_hotkey_esc")
            result = await asyncio.wait_for(mission_task, timeout=4.0)

            assert stop_report["android_stop_sent"] is True
            assert result.status == "cancelled"
            assert result.windows_summary is None
            assert coord.public_status()["handoff_stage"] == "stopped"
            assert orch._stop_event.is_set() is True

            # Verify DroidPilot server received exact STOP command
            for _ in range(25):
                if server.stop_commands:
                    break
                await asyncio.sleep(0.02)
            assert len(server.stop_commands) >= 1
            assert server.stop_commands[0]["type"] == "STOP"
        finally:
            await coord.disconnect()


async def test_remote_safety_gate_mirroring_approve_and_reject_paths() -> None:
    """DroidPilot SAFETY_PAUSE -> HUD mirrored card -> APPROVE_SAFETY / STOP (no bypass)."""
    token = generate_mesh_token()
    orch, _ = _build_local_orchestrator()

    # ── Path A: Approve from Windows HUD -> APPROVE_SAFETY -> completes cleanly ──
    async with MockDroidPilotServer(
        token=token, step_delay_s=0.02, require_safety_approval=True
    ) as server:
        client = DroidPilotBridgeClient(host="127.0.0.1", port=server.port, token=token)
        coord = MeshCoordinator(bridge_client=client, orchestrator_getter=lambda: orch)
        try:
            await coord.connect(host="127.0.0.1", port=server.port, token=token)
            task = asyncio.create_task(
                coord.execute_mesh_mission(
                    "/mesh Checkout SSD NVMe 1TB on Android "
                    "-> Open Notepad and record Android Mesh summary: {{android_result}}"
                )
            )
            # Wait for mirrored SAFETY_PAUSE to surface on GhostOS coordinator
            for _ in range(50):
                if coord.pending_safety is not None:
                    break
                await asyncio.sleep(0.02)
            assert coord.pending_safety is not None
            assert coord.pending_safety.event_type == "SAFETY_PAUSE"
            assert coord.public_status()["handoff_stage"] == "android_safety_pause"
            assert not task.done()  # Strictly paused, never bypassed!

            # User clicks Approve on GhostOS Desktop HUD
            res = await coord.resolve_remote_safety("approve")
            assert res["command"] == "APPROVE_SAFETY"
            outcome = await asyncio.wait_for(task, timeout=5.0)
            assert outcome.status == "completed"
            assert len(server.approve_commands) == 1
            assert server.approve_commands[0]["type"] == "APPROVE_SAFETY"
        finally:
            await coord.disconnect()

    # ── Path B: Reject/Cancel from Windows HUD -> STOP -> Windows step skipped ──
    orch2, _ = _build_local_orchestrator()
    async with MockDroidPilotServer(
        token=token,
        step_delay_s=0.02,
        require_safety_approval=True,
        emit_guardian_alert=True,
    ) as server2:
        client2 = DroidPilotBridgeClient(host="127.0.0.1", port=server2.port, token=token)
        coord2 = MeshCoordinator(bridge_client=client2, orchestrator_getter=lambda: orch2)
        try:
            await coord2.connect(host="127.0.0.1", port=server2.port, token=token)
            task2 = asyncio.create_task(
                coord2.execute_mesh_mission(
                    "/mesh Transfer balance on Android -> Open Notepad"
                )
            )
            for _ in range(50):
                if coord2.pending_safety is not None:
                    break
                await asyncio.sleep(0.02)
            assert coord2.pending_safety is not None
            assert coord2.pending_safety.event_type == "GUARDIAN_ALERT"

            rej = await coord2.resolve_remote_safety("reject")
            assert rej["command"] == "STOP"
            outcome2 = await asyncio.wait_for(task2, timeout=5.0)
            assert outcome2.status == "cancelled"
            assert outcome2.windows_summary is None
            assert len(server2.stop_commands) >= 1
        finally:
            await coord2.disconnect()


def test_fastapi_mesh_rest_and_ws_endpoints() -> None:
    """Verify REST `/api/mesh/*` loopback security, simulation flow, and WS `/ws/hud` gating."""
    settings = GhostSettings(host="127.0.0.1", provider="mock", step_delay_ms=0, dry_run=True)
    runtime = GhostRuntime(settings=settings)
    app = create_app(runtime)

    with TestClient(app) as client:
        # 1. Initial offline status
        st = client.get("/api/mesh/status")
        assert st.status_code == 200
        assert st.json()["connected"] is False
        assert st.json()["protocol_version"] == "3.1"

        # 2. Reject non-loopback host via REST
        bad_conn = client.post(
            "/api/mesh/connect",
            json={"host": "192.168.1.99", "port": 8765, "token": "abc123456"},
        )
        assert bad_conn.status_code == 422

        # 3. WS `/mesh` while offline returns actionable error
        with client.websocket_connect("/ws/hud") as ws:
            init = ws.receive_json()
            assert init["type"] == "state_update"
            ws.send_json(
                {
                    "type": "start_task",
                    "prompt": "/mesh Compare SSD prices",
                    "mode": "AUTO_ACT",
                }
            )
            err = ws.receive_json()
            assert err["type"] == "error"
            assert err["code"] == "mesh_offline"

        # 4. Run full deterministic loopback simulation synchronously (`wait=True`)
        sim = client.post(
            "/api/mesh/simulate",
            json={"step_delay_s": 0.02, "wait": True},
        )
        assert sim.status_code == 200
        sim_body = sim.json()
        assert sim_body["accepted"] is True
        assert sim_body["simulated"] is True
        assert sim_body["status"] == "completed"
        assert "Samsung 990 PRO" in sim_body["shared_context"]["android_top_pick"]
        assert "token" not in sim_body["mesh"]  # never expose plaintext token

        # 5. List Android availableSkills after simulation connected
        skills = client.get("/api/mesh/skills")
        assert skills.status_code == 200
        assert skills.json()["connected"] is True
        assert len(skills.json()["skills"]) == 3
        assert skills.json()["skills"][0]["id"] == 42

        # 6. Dual-device stop & disconnect
        stop = client.post("/api/mesh/stop", json={"reason": "test_esc"})
        assert stop.status_code == 200
        assert stop.json()["android_stop_sent"] is True

        disc = client.post("/api/mesh/disconnect")
        assert disc.status_code == 200
        assert disc.json()["connected"] is False


def test_shared_mesh_context_template_substitution_preserves_json_braces() -> None:
    ctx = SharedMeshContext(
        correlation_id="corr-1",
        android_result="Found 3 options",
        android_top_pick="Samsung 990 PRO",
        android_json='{"topPick":"Samsung 990 PRO","price":"Rp1.495.000"}',
        android_status="SUCCESS",
        android_mode="RESEARCH_COMPARE",
    )
    rendered = ctx.render_template(
        "Result={{android_result}} | Pick={{android_top_pick}} | Raw={{android_json}}"
    )
    assert rendered == (
        'Result=Found 3 options | Pick=Samsung 990 PRO | '
        'Raw={"topPick":"Samsung 990 PRO","price":"Rp1.495.000"}'
    )


async def test_ws_hud_emergency_stop_and_mesh_safety_response() -> None:
    """Verify runtime `emergency_stop` sends STOP and safety mirror resolves cleanly."""
    settings = GhostSettings(host="127.0.0.1", provider="mock", step_delay_ms=0, dry_run=True)
    runtime = GhostRuntime(settings=settings)
    token = generate_mesh_token()

    async with MockDroidPilotServer(
        token=token, step_delay_s=0.02, require_safety_approval=True
    ) as server:
        await runtime.mesh.connect(host="127.0.0.1", port=server.port, token=token)
        try:
            task = asyncio.create_task(
                runtime.mesh.execute_mesh_mission(
                    "/mesh Checkout SSD NVMe on Android -> Open Notepad"
                )
            )
            for _ in range(50):
                if runtime.mesh.pending_safety is not None:
                    break
                await asyncio.sleep(0.02)
            assert runtime.mesh.pending_safety is not None

            # Simulate HUD sending `mesh_safety_response` approval
            res = await runtime.mesh.resolve_remote_safety("approve")
            assert res["command"] == "APPROVE_SAFETY"
            outcome = await asyncio.wait_for(task, timeout=5.0)
            assert outcome.status == "completed"

            # Global Esc emergency_stop propagates STOP to DroidPilot
            stop_info = await runtime.emergency_stop("global_hotkey_esc")
            assert stop_info["android_stop_sent"] is True
            for _ in range(25):
                if server.stop_commands:
                    break
                await asyncio.sleep(0.02)
            assert len(server.stop_commands) >= 1
        finally:
            await runtime.shutdown()
