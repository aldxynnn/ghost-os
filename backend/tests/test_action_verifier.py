"""Unit tests for ActionVerifier screen diffing and selective recovery."""

from __future__ import annotations

from ghost_os.recovery.action_verifier import ActionVerifier, RecoveryStrategy
from ghost_os.schemas import (
    ActionType,
    ExecutionResult,
    PlannedAction,
    Rect,
    UIElementNode,
)
from tests.conftest import build_state


def test_compute_diff_detects_added_removed_value_and_window_changes() -> None:
    verifier = ActionVerifier()
    before = build_state(
        [
            UIElementNode(
                control_type="EditControl",
                name="Editor",
                value="draft",
                rect=Rect(left=20, top=20, right=400, bottom=200),
                has_keyboard_focus=True,
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="OldBtn",
                rect=Rect(left=20, top=220, right=120, bottom=260),
            ),
        ],
        window_title="Untitled - Notepad",
    )
    after = build_state(
        [
            UIElementNode(
                control_type="EditControl",
                name="Editor",
                value="draft updated",
                rect=Rect(left=20, top=20, right=400, bottom=200),
                has_keyboard_focus=False,
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="SavedBadge",
                rect=Rect(left=20, top=220, right=150, bottom=260),
                has_keyboard_focus=True,
            ),
        ],
        window_title="*Untitled - Notepad",
    )

    diff = verifier.compute_diff(before, after)
    assert diff.hash_changed is True
    assert diff.structure_changed is True
    assert diff.window_changed is True
    assert diff.focus_changed is True
    assert diff.added_count == 1
    assert diff.removed_count == 1
    assert diff.value_changed_count == 1
    assert 0.0 < diff.diff_score <= 1.0


def test_verify_click_succeeds_when_screen_hash_changes() -> None:
    verifier = ActionVerifier()
    before = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="Next",
                rect=Rect(left=10, top=10, right=90, bottom=40),
            )
        ]
    )
    after = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="Finish",
                rect=Rect(left=10, top=10, right=90, bottom=40),
            )
        ]
    )
    res = verifier.verify(
        action=PlannedAction(action=ActionType.CLICK, target_ref="e1", target_label="Next"),
        execution=ExecutionResult(success=True, action=ActionType.CLICK),
        before=before,
        after=after,
    )
    assert res.verified is True
    assert res.strategy == RecoveryStrategy.NONE


def test_verify_selects_retry_on_first_no_diff_miss() -> None:
    verifier = ActionVerifier(max_consecutive_failures=3)
    same = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="A",
                rect=Rect(left=10, top=10, right=80, bottom=40),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="B",
                rect=Rect(left=90, top=10, right=160, bottom=40),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="C",
                rect=Rect(left=170, top=10, right=240, bottom=40),
            ),
        ]
    )
    res = verifier.verify(
        action=PlannedAction(action=ActionType.CLICK, target_ref="e1", target_label="A"),
        execution=ExecutionResult(success=True, action=ActionType.CLICK),
        before=same,
        after=same,
        consecutive_failures=0,
    )
    assert res.verified is False
    assert res.strategy == RecoveryStrategy.RETRY_ACTION
    assert res.recovery_action is not None
    assert res.recovery_action.source == "local_recovery"


def test_verify_selects_refocus_when_foreground_drifts() -> None:
    verifier = ActionVerifier(max_consecutive_failures=3)
    before = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="Save",
                rect=Rect(left=10, top=10, right=90, bottom=40),
            )
        ],
        window_title="Untitled - Notepad",
    )
    drifted = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="Start",
                rect=Rect(left=10, top=10, right=90, bottom=40),
            )
        ],
        window_title="Teams Notification",
    )
    res = verifier.verify(
        action=PlannedAction(action=ActionType.CLICK, target_ref="e1", target_label="Save"),
        execution=ExecutionResult(
            success=False, action=ActionType.CLICK, error_code="click_blocked"
        ),
        before=before,
        after=drifted,
        expected_window_hint="Notepad",
    )
    assert res.verified is False
    assert res.strategy == RecoveryStrategy.REFOCUS_WINDOW
    assert res.recovery_action is not None
    assert res.recovery_action.action == ActionType.FOCUS_WINDOW


def test_verify_selects_scroll_on_out_of_bounds_error() -> None:
    verifier = ActionVerifier()
    state = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="A",
                rect=Rect(left=10, top=10, right=80, bottom=40),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="B",
                rect=Rect(left=90, top=10, right=160, bottom=40),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="C",
                rect=Rect(left=170, top=10, right=240, bottom=40),
            ),
        ]
    )
    res = verifier.verify(
        action=PlannedAction(action=ActionType.CLICK, target_label="BottomBtn"),
        execution=ExecutionResult(
            success=False,
            action=ActionType.CLICK,
            error_code="coordinate_out_of_bounds:(500,1400)",
        ),
        before=state,
        after=state,
    )
    assert res.strategy == RecoveryStrategy.SCROLL_INTO_VIEW
    assert res.recovery_action is not None
    assert res.recovery_action.action == ActionType.SCROLL


def test_verify_escalates_vision_after_repeated_no_change_or_sparse_tree() -> None:
    verifier = ActionVerifier(max_consecutive_failures=4)
    dense = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="A",
                rect=Rect(left=10, top=10, right=80, bottom=40),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="B",
                rect=Rect(left=90, top=10, right=160, bottom=40),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="C",
                rect=Rect(left=170, top=10, right=240, bottom=40),
            ),
        ]
    )
    res = verifier.verify(
        action=PlannedAction(action=ActionType.CLICK, target_ref="e1"),
        execution=ExecutionResult(success=True, action=ActionType.CLICK),
        before=dense,
        after=dense,
        consecutive_failures=1,  # becomes 2 inside _select_recovery
    )
    assert res.strategy == RecoveryStrategy.ESCALATE_VISION


def test_verify_detects_ping_pong_and_stagnant_hash_cycles() -> None:
    verifier = ActionVerifier(max_consecutive_failures=5)
    assert verifier.detect_hash_cycle(["h1", "h2", "h1", "h2"]) is True
    assert verifier.detect_hash_cycle(["h1", "h1", "h1", "h1"]) is True
    assert verifier.detect_hash_cycle(["h1", "h2", "h3", "h4"]) is False

    same = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="A",
                rect=Rect(left=10, top=10, right=80, bottom=40),
            )
        ]
    )
    h = same.screen_hash
    res = verifier.verify(
        action=PlannedAction(action=ActionType.CLICK, target_ref="e1"),
        execution=ExecutionResult(success=True, action=ActionType.CLICK),
        before=same,
        after=same,
        recent_hashes=[h, h, h],
    )
    assert res.loop_detected is True
    assert res.strategy == RecoveryStrategy.ABORT_LOOP
