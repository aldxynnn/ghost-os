"""Unit & integration tests for Semantic Skill Recorder, Storage, Replay, and `/skill` flows."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ghost_os.api.server import GhostRuntime, create_app
from ghost_os.config import GhostSettings
from ghost_os.executor.action_executor import ActionExecutor, DryRunInputBackend
from ghost_os.history import SessionHistoryStore
from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.observer.uia_observer import MockObserver, build_demo_desktop_snapshot
from ghost_os.orchestrator.agent_orchestrator import AgentOrchestrator
from ghost_os.planner.mock_planner import MockPlanner
from ghost_os.safety.safety_guard import SafetyApprovalRegistry, SafetyGuard
from ghost_os.schemas import (
    ActionType,
    AgentMode,
    AgentPhase,
    PlannedAction,
    Rect,
    StateEventMessage,
    UIElementNode,
)
from ghost_os.skills import (
    SKILL_STEP_TOKENS_SAVED,
    SkillDefinition,
    SkillRecorder,
    SkillReplayer,
    SkillStep,
    SkillStorage,
    UIASelector,
    default_skills_dir,
    parse_skill_command,
    resolve_selector,
    slugify_skill_name,
    validate_skill_slug,
)
from tests.conftest import build_state


def test_default_skills_dir_uses_appdata_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APPDATA", r"C:\Users\tester\AppData\Roaming")
    resolved = default_skills_dir()
    assert resolved.parts[-2:] == ("GhostOS", "skills")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Draft Release Notes", "draft-release-notes"),
        ("/Export_Q4 Report!!", "export_q4-report"),
        ("  My--Skill  ", "my-skill"),
    ],
)
def test_slugify_skill_name_normalizes_cleanly(raw: str, expected: str) -> None:
    assert slugify_skill_name(raw) == expected


@pytest.mark.parametrize("bad_slug", ["", "   ", "../secret", "a/b", r"a\b", "-leading", "a..b"])
def test_validate_skill_slug_rejects_traversal_and_invalid_chars(bad_slug: str) -> None:
    with pytest.raises(ValueError):
        validate_skill_slug(bad_slug)


def test_parse_skill_command_handles_slug_args_and_non_commands() -> None:
    assert parse_skill_command("/draft-notes") == ("draft-notes", "")
    assert parse_skill_command("  /Export_Report Q4 summary  ") == (
        "export_report",
        "Q4 summary",
    )
    assert parse_skill_command("Open Notepad") is None
    assert parse_skill_command("// not a skill") is None
    assert parse_skill_command("/ spaces") is None


def test_skill_storage_atomic_crud_run_count_and_corrupt_tolerance(tmp_path: Path) -> None:
    storage = SkillStorage(tmp_path / "skills")
    assert storage.list_skills() == []

    skill = SkillDefinition(
        slug="save-draft",
        name="Save Draft",
        description="Type notes and click Save Draft",
        tags=["Notepad", "notepad", "FAST"],
        steps=[
            SkillStep(
                index=99,  # Should be normalized to 1 on save
                action=ActionType.CLICK,
                selector=UIASelector(role="btn", name="Save Draft", automation_id="btnSave"),
                fallback_rect=Rect(left=500, top=600, right=620, bottom=636),
                target_label="Save Draft",
            )
        ],
    )
    saved = storage.save_skill(skill)
    assert saved.steps[0].index == 1
    assert saved.tags == ["notepad", "fast"]
    assert storage.exists("save-draft") is True
    assert (tmp_path / "skills" / "save-draft.json").is_file()

    # Corrupt file is skipped safely without crashing list_skills()
    (tmp_path / "skills" / "broken.json").write_text("{not valid json", encoding="utf-8")
    summaries = storage.list_skills()
    assert len(summaries) == 1
    assert summaries[0].slug == "save-draft"
    assert summaries[0].step_count == 1

    # Increment run counter preserves created_at
    ran = storage.record_run("save-draft")
    assert ran is not None
    assert ran.run_count == 1
    assert ran.last_run_at is not None
    assert ran.created_at == saved.created_at

    # Path traversal query never escapes directory
    assert storage.get_skill("../outside") is None
    assert storage.delete_skill("../outside") is False

    assert storage.delete_skill("save-draft") is True
    assert storage.exists("save-draft") is False
    assert storage.delete_skill("save-draft") is False


def test_skill_recorder_lifecycle_hit_test_undo_and_password_masking(tmp_path: Path) -> None:
    storage = SkillStorage(tmp_path / "skills")
    recorder = SkillRecorder(storage)

    state = build_state(
        [
            UIElementNode(
                control_type="PaneControl",
                name="Form Container",
                rect=Rect(left=100, top=100, right=700, bottom=500),
                children=[
                    UIElementNode(
                        control_type="EditControl",
                        name="Password",
                        automation_id="txtPassword",
                        rect=Rect(left=140, top=160, right=440, bottom=196),
                        is_password=True,
                        has_keyboard_focus=True,
                    ),
                    UIElementNode(
                        control_type="ButtonControl",
                        name="Save Draft",
                        automation_id="btnSave",
                        rect=Rect(left=500, top=420, right=640, bottom=456),
                    ),
                ],
            )
        ]
    )

    status = recorder.start("Login & Save", description="Safe test skill", tags=["Demo"])
    assert status.recording is True
    assert status.slug == "login-save"

    # Starting a second recording while active fails fast
    with pytest.raises(RuntimeError, match="Already recording"):
        recorder.start("Another")

    # Cannot save empty skill
    with pytest.raises(ValueError, match="empty skill"):
        recorder.stop(save=True)
    # Re-check still recording after failed save validation
    assert recorder.is_recording is True

    # Password field text is automatically masked to {{input}} placeholder
    pw_el = next(el for el in state.elements if el.password)
    pw_step = recorder.record_action(
        PlannedAction(
            action=ActionType.TYPE,
            target_ref=pw_el.ref,
            target_rect=pw_el.rect,
            target_label="Password",
            text="super-secret-password-123",
        ),
        state,
    )
    assert pw_step is not None
    assert pw_step.text == "{{input}}"
    assert "super-secret" not in (pw_step.text or "")
    assert pw_step.selector is not None
    assert pw_step.selector.automation_id == "txtPassword"

    # Pointer hit-test picks deepest smallest child button instead of outer container pane
    click_step = recorder.capture_pointer_click((560, 438), state)
    assert click_step.selector is not None
    assert click_step.selector.automation_id == "btnSave"
    assert click_step.target_label == "Save Draft"
    assert click_step.fallback_point == (560, 438)

    # Undo removes last step
    after_undo = recorder.undo_last_step()
    assert after_undo.step_count == 1

    # Capture focused element from MockObserver
    obs = MockObserver([build_demo_desktop_snapshot(include_update_popup=False)])
    focused_step = recorder.capture_focused_element(obs, action=ActionType.CLICK)
    assert focused_step.index == 2

    saved = recorder.stop(save=True)
    assert saved is not None
    assert saved.slug == "login-save"
    assert len(saved.steps) == 2
    assert recorder.is_recording is False

    # Start & cancel writes nothing
    recorder.start("Temp Cancel")
    recorder.cancel()
    assert recorder.is_recording is False
    assert storage.exists("temp-cancel") is False


def test_selector_resolution_priority_and_coordinate_fallback() -> None:
    state = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="Simpan Draf Sekarang",
                automation_id="btn_save_v2",
                rect=Rect(left=400, top=500, right=560, bottom=536),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="Export PDF",
                rect=Rect(left=600, top=500, right=720, bottom=536),
            ),
            UIElementNode(
                control_type="MenuItemControl",
                name="Settings",
                rect=Rect(left=20, top=40, right=90, bottom=66),
            ),
        ]
    )

    # 1. AutomationId wins even when label changed
    m_aid = resolve_selector(
        SkillStep(
            index=1,
            action=ActionType.CLICK,
            selector=UIASelector(role="btn", name="Old Save", automation_id="btn_save_v2"),
            fallback_rect=Rect(left=1, top=1, right=10, bottom=10),
        ),
        state,
    )
    assert m_aid.strategy == "selector:aid"
    assert m_aid.rect == Rect(left=400, top=500, right=560, bottom=536)

    # 2. Exact role + name
    m_rn = resolve_selector(
        SkillStep(
            index=2,
            action=ActionType.CLICK,
            selector=UIASelector(role="btn", name="export pdf"),
        ),
        state,
    )
    assert m_rn.strategy == "selector:role+name"
    assert m_rn.element is not None and m_rn.element.name == "Export PDF"

    # 3. Exact name regardless of role
    m_name = resolve_selector(
        SkillStep(
            index=3,
            action=ActionType.CLICK,
            selector=UIASelector(role="btn", name="settings"),
        ),
        state,
    )
    assert m_name.strategy == "selector:name"
    assert m_name.element is not None and m_name.element.name == "Settings"

    # 4. Fuzzy substring with same role
    m_fuzzy = resolve_selector(
        SkillStep(
            index=4,
            action=ActionType.CLICK,
            selector=UIASelector(role="btn", name="simpan draf"),
        ),
        state,
    )
    assert m_fuzzy.strategy == "selector:fuzzy"
    assert m_fuzzy.element is not None and m_fuzzy.element.aid == "btn_save_v2"

    # 5. Fallback rect when UIA element moved/missing
    fb_rect = Rect(left=120, top=220, right=240, bottom=260)
    m_rect = resolve_selector(
        SkillStep(
            index=5,
            action=ActionType.CLICK,
            selector=UIASelector(role="btn", name="Missing Button"),
            fallback_rect=fb_rect,
        ),
        state,
    )
    assert m_rect.strategy == "fallback:rect"
    assert m_rect.element is None
    assert m_rect.rect == fb_rect

    # 6. Fallback point expanded to rect
    m_pt = resolve_selector(
        SkillStep(
            index=6,
            action=ActionType.CLICK,
            selector=UIASelector(role="btn", name="Missing Point"),
            fallback_point=(300, 400),
        ),
        state,
    )
    assert m_pt.strategy == "fallback:point"
    assert m_pt.rect is not None
    assert m_pt.rect.center == (300, 400)

    # Template args substitution inside SkillReplayer
    replayer = SkillReplayer(
        SkillDefinition(
            slug="quick-note",
            name="Quick Note",
            steps=[
                SkillStep(
                    index=1,
                    action=ActionType.TYPE,
                    text="Release: {{args}} ({{input}})",
                    fallback_rect=fb_rect,
                )
            ],
        ),
        args_text="v2.0.0",
    )
    act, _, _ = replayer.next_action(state)
    assert act.text == "Release: v2.0.0 (v2.0.0)"
    assert act.source == "local_skill"
    done_act, _, _ = replayer.next_action(state)
    assert done_act.action == ActionType.DONE


async def test_orchestrator_replays_skill_zero_token_with_ghost_cursor_and_safety_gate(
    mock_settings: GhostSettings,
) -> None:
    approvals = SafetyApprovalRegistry()
    backend = DryRunInputBackend()
    planner = MockPlanner(simulated_latency_ms=0)
    orch = AgentOrchestrator(
        settings=mock_settings,
        observer=MockObserver(),
        serializer=CompactSerializer(),
        executor=ActionExecutor(backend=backend, approval_registry=approvals, dry_run=True),
        planner=planner,
        safety_guard=SafetyGuard(approval_registry=approvals),
    )

    skill = SkillDefinition(
        slug="notepad-quick-save",
        name="Notepad Quick Save",
        steps=[
            SkillStep(
                index=1,
                action=ActionType.TYPE,
                selector=UIASelector(role="edit", name="Text Editor"),
                target_label="Text Editor",
                text="GhostOS v2.0 semantic replay {{args}}",
            ),
            SkillStep(
                index=2,
                action=ActionType.CLICK,
                selector=UIASelector(role="btn", name="Save Draft"),
                target_label="Save Draft",
            ),
        ],
    )

    summary = await orch.run(
        "/notepad-quick-save shipped!",
        mode=AgentMode.AUTO_ACT,
        skill=skill,
        skill_args="shipped!",
    )

    assert summary.final_phase == AgentPhase.COMPLETED
    assert summary.skill_slug == "notepad-quick-save"
    assert planner.call_count == 0
    assert summary.metrics.llm_calls == 0
    assert summary.metrics.tokens_saved_estimate >= 2 * SKILL_STEP_TOKENS_SAVED
    assert any(
        ev["op"] == "type_text" and "shipped!" in str(ev.get("text", ""))
        for ev in backend.events
    )

    # Ghost Cursor telemetry: deduplicate by action_seq (ACTING + initial VERIFYING share one seq)
    by_seq = {h.action_seq: h for h in summary.highlights_emitted if h.variant == "active"}
    act_highlights = [by_seq[seq] for seq in sorted(by_seq)]
    assert len(act_highlights) >= 2
    assert act_highlights[0].action_badge == "TYPE"
    assert act_highlights[0].is_skill_replay is True
    assert act_highlights[1].action_badge == "CLICK"
    assert act_highlights[1].prev_rect is not None

    # Destructive skill step MUST still be intercepted by SafetyGuard
    paused: list[StateEventMessage] = []

    async def on_state(ev: StateEventMessage) -> None:
        if ev.phase == AgentPhase.SAFETY_PAUSE and ev.safety_prompt is not None:
            paused.append(ev)
            orch.submit_safety_decision(ev.safety_prompt.confirmation_id, "reject")

    orch.on_state = on_state
    danger_skill = SkillDefinition(
        slug="danger-del",
        name="Danger Delete",
        steps=[
            SkillStep(
                index=1,
                action=ActionType.CLICK,
                target_label="Delete Permanently",
                fallback_rect=Rect(left=780, top=700, right=940, bottom=734),
            )
        ],
    )
    danger_summary = await orch.run("/danger-del", mode=AgentMode.AUTO_ACT, skill=danger_skill)
    assert len(paused) == 1
    assert danger_summary.final_phase == AgentPhase.STOPPED


def test_skills_rest_api_ws_slash_invoke_and_session_conversion(tmp_path: Path) -> None:
    settings = GhostSettings(
        host="127.0.0.1",
        provider="mock",
        step_delay_ms=0,
        dry_run=True,
        skills_dir=str(tmp_path / "skills"),
        history_dir=str(tmp_path / "history"),
    )
    runtime = GhostRuntime(
        settings=settings,
        skill_storage=SkillStorage(tmp_path / "skills"),
        history_store=SessionHistoryStore(tmp_path / "history"),
    )
    client = TestClient(create_app(runtime))

    # Start recording -> append two steps -> stop & save
    r_start = client.post(
        "/api/skills/record/start",
        json={"name": "Write & Save", "description": "Notepad demo", "tags": ["demo"]},
    )
    assert r_start.status_code == 200
    assert r_start.json()["recording"]["slug"] == "write-save"

    r_step1 = client.post(
        "/api/skills/record/step",
        json={"action": "type", "target_label": "Text Editor", "text": "Hello v2"},
    )
    assert r_step1.status_code == 200

    r_step2 = client.post(
        "/api/skills/record/step",
        json={"action": "click", "target_label": "Save Draft"},
    )
    assert r_step2.status_code == 200

    r_stop = client.post("/api/skills/record/stop", json={"save": True})
    assert r_stop.status_code == 200
    assert r_stop.json()["saved"] is True
    assert r_stop.json()["skill"]["slug"] == "write-save"

    listed = client.get("/api/skills").json()
    assert len(listed["skills"]) == 1
    assert listed["skills"][0]["step_count"] == 2

    # Unknown slash skill over WebSocket yields clear skill_not_found error
    with client.websocket_connect("/ws/hud") as ws:
        _ = ws.receive_json()  # initial IDLE
        ws.send_json({"type": "start_task", "prompt": "/does-not-exist", "mode": "AUTO_ACT"})
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["code"] == "skill_not_found"

        # Valid slash skill executes and persists session history
        ws.send_json({"type": "start_task", "prompt": "/write-save", "mode": "AUTO_ACT"})
        deadline = time.monotonic() + 5.0
        final_event = None
        while time.monotonic() < deadline:
            msg = ws.receive_json()
            if msg["type"] == "state_update" and msg["active"] is False and msg["run_id"]:
                final_event = msg
                break
        assert final_event is not None
        assert final_event["phase"] == "COMPLETED"
        run_id = final_event["run_id"]

    # Run count incremented
    detail = client.get("/api/skills/write-save").json()["skill"]
    assert detail["run_count"] == 1

    # Session recorded in Time-Travel history & convertible to a new skill
    sessions = client.get("/api/sessions").json()["sessions"]
    assert any(s["run_id"] == run_id for s in sessions)
    conv = client.post(
        f"/api/skills/from-session/{run_id}",
        json={"name": "Cloned From Replay"},
    )
    assert conv.status_code == 200
    assert conv.json()["skill"]["slug"] == "cloned-from-replay"

    # Cleanup endpoints
    assert client.delete("/api/skills/cloned-from-replay").status_code == 200
    assert client.delete(f"/api/sessions/{run_id}").status_code == 200
