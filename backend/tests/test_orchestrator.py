"""End-to-end async unit tests for AgentOrchestrator (AUTO_ACT & COPILOT_AR with MockPlanner)."""

from __future__ import annotations

import asyncio

from ghost_os.config import GhostSettings
from ghost_os.executor.action_executor import ActionExecutor, DryRunInputBackend
from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.observer.uia_observer import MockObserver, build_demo_desktop_snapshot
from ghost_os.orchestrator.agent_orchestrator import AgentOrchestrator
from ghost_os.planner.mock_planner import MockPlanner
from ghost_os.safety.safety_guard import SafetyApprovalRegistry, SafetyGuard
from ghost_os.schemas import AgentMode, AgentPhase, StateEventMessage


def _make_orchestrator(
    settings: GhostSettings,
    *,
    observer: MockObserver | None = None,
    on_state=None,
) -> tuple[AgentOrchestrator, DryRunInputBackend]:
    approvals = SafetyApprovalRegistry()
    backend = DryRunInputBackend()
    executor = ActionExecutor(backend=backend, approval_registry=approvals, dry_run=True)
    orch = AgentOrchestrator(
        settings=settings,
        observer=observer or MockObserver(),
        serializer=CompactSerializer(),
        executor=executor,
        planner=MockPlanner(simulated_latency_ms=0),
        safety_guard=SafetyGuard(approval_registry=approvals),
        on_state=on_state,
    )
    return orch, backend


async def test_auto_act_completes_notepad_workflow_with_zero_token_popup_intercept(
    mock_settings: GhostSettings,
) -> None:
    observed_phases: list[AgentPhase] = []

    async def on_state(event: StateEventMessage) -> None:
        observed_phases.append(event.phase)

    orch, backend = _make_orchestrator(mock_settings, on_state=on_state)
    summary = await orch.run(
        "Open Notepad, dismiss pop-up, write GhostOS release notes, and save draft",
        mode=AgentMode.AUTO_ACT,
        max_steps=10,
    )

    assert summary.final_phase == AgentPhase.COMPLETED
    assert summary.metrics.popups_intercepted >= 1
    assert summary.metrics.local_zero_token_actions >= 1
    assert summary.metrics.tokens_saved_estimate > 0
    assert summary.metrics.tokens_used == 0
    assert AgentPhase.OBSERVING in observed_phases
    assert AgentPhase.FAST_LOCAL in observed_phases
    assert AgentPhase.AI_PLANNING in observed_phases
    assert AgentPhase.ACTING in observed_phases
    assert AgentPhase.VERIFYING in observed_phases
    assert any(ev["op"] == "type_text" for ev in backend.events)
    assert len(summary.highlights_emitted) >= 3


async def test_auto_act_safety_gate_reject_blocks_destructive_click(
    mock_settings: GhostSettings,
) -> None:
    paused_events: list[StateEventMessage] = []
    orch_holder: list[AgentOrchestrator] = []

    async def on_state(event: StateEventMessage) -> None:
        if event.phase == AgentPhase.SAFETY_PAUSE and event.safety_prompt is not None:
            paused_events.append(event)
            # Reject via simulated HUD user click
            orch_holder[0].submit_safety_decision(event.safety_prompt.confirmation_id, "reject")

    orch, backend = _make_orchestrator(mock_settings, on_state=on_state)
    orch_holder.append(orch)

    summary = await orch.run(
        "Delete permanently all old drafts in Notepad",
        mode=AgentMode.AUTO_ACT,
        max_steps=6,
    )

    assert len(paused_events) == 1
    assert paused_events[0].highlight.variant == "safety"
    assert paused_events[0].safety_prompt is not None
    assert summary.final_phase == AgentPhase.STOPPED
    assert summary.metrics.safety_pauses == 1
    assert backend.events == []  # Destructive click was NEVER executed


async def test_auto_act_safety_gate_approve_allows_raw_shell_with_single_use_token(
    mock_settings: GhostSettings,
) -> None:
    orch_holder: list[AgentOrchestrator] = []

    async def on_state(event: StateEventMessage) -> None:
        if event.phase == AgentPhase.SAFETY_PAUSE and event.safety_prompt is not None:
            orch_holder[0].submit_safety_decision(event.safety_prompt.confirmation_id, "approve")

    orch, backend = _make_orchestrator(mock_settings, on_state=on_state)
    orch_holder.append(orch)

    summary = await orch.run(
        "Run terminal command rm -rf C:\\temp\\cache",
        mode=AgentMode.AUTO_ACT,
        max_steps=5,
    )

    assert summary.metrics.safety_pauses == 1
    assert summary.final_phase == AgentPhase.COMPLETED
    assert any(
        ev["op"] == "open_app" and ev["executable"] == "powershell.exe" for ev in backend.events
    )


async def test_emergency_stop_immediately_unblocks_safety_pause(
    mock_settings: GhostSettings,
) -> None:
    pause_seen = asyncio.Event()

    async def on_state(event: StateEventMessage) -> None:
        if event.phase == AgentPhase.SAFETY_PAUSE:
            pause_seen.set()

    orch, backend = _make_orchestrator(mock_settings, on_state=on_state)
    task = asyncio.create_task(
        orch.run("Delete permanently everything", mode=AgentMode.AUTO_ACT, max_steps=5)
    )
    await asyncio.wait_for(pause_seen.wait(), timeout=2.0)
    assert orch.emergency_stop("user_hotkey_esc") is True
    summary = await asyncio.wait_for(task, timeout=2.0)

    assert summary.final_phase == AgentPhase.STOPPED
    assert backend.events == []


async def test_copilot_ar_emits_rect_guidance_and_never_auto_clicks(
    mock_settings: GhostSettings,
) -> None:
    guided_events: list[StateEventMessage] = []
    orch_holder: list[AgentOrchestrator] = []

    async def on_state(event: StateEventMessage) -> None:
        if event.phase == AgentPhase.GUIDING:
            guided_events.append(event)
            orch_holder[0].advance_copilot("next")

    observer = MockObserver([build_demo_desktop_snapshot(include_update_popup=False)])
    orch, backend = _make_orchestrator(mock_settings, observer=observer, on_state=on_state)
    orch_holder.append(orch)

    summary = await orch.run(
        "Guide me step-by-step to edit draft and open Settings in Notepad",
        mode=AgentMode.COPILOT_AR,
        max_steps=8,
    )

    assert summary.mode == AgentMode.COPILOT_AR
    assert summary.final_phase == AgentPhase.COMPLETED
    assert len(guided_events) >= 2
    for ev in guided_events:
        assert ev.highlight.visible is True
        assert ev.highlight.rect is not None
        assert ev.highlight.rect.width > 0 and ev.highlight.rect.height > 0
        assert ev.highlight.instruction
        assert ev.highlight.variant == "guide"
    # Critical invariant: Co-Pilot AR NEVER dispatches any automatic click or keystroke!
    assert backend.events == []
