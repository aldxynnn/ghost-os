"""Unit tests for ActionExecutor coordinate safety and raw-shell approval gating."""

from __future__ import annotations

from ghost_os.executor.action_executor import (
    ActionExecutor,
    DryRunInputBackend,
    VirtualDesktopBounds,
)
from ghost_os.safety.safety_guard import SafetyApprovalRegistry
from ghost_os.schemas import ActionType, PlannedAction, Rect


def test_executor_clicks_exact_bounding_box_center() -> None:
    backend = DryRunInputBackend()
    executor = ActionExecutor(
        backend=backend,
        bounds=VirtualDesktopBounds(left=0, top=0, right=1920, bottom=1080),
        dry_run=True,
    )
    res = executor.execute(
        PlannedAction(
            action=ActionType.CLICK,
            target_rect=Rect(left=100, top=200, right=300, bottom=260),
        )
    )
    assert res.success is True
    assert res.click_point == (200, 230)
    assert backend.events[-1] == {"op": "click", "x": 200, "y": 230, "clicks": 1, "button": "left"}


def test_executor_supports_double_click_type_hotkey_scroll_and_focus() -> None:
    backend = DryRunInputBackend()
    executor = ActionExecutor(
        backend=backend,
        bounds=VirtualDesktopBounds(0, 0, 1920, 1080),
        dry_run=True,
    )
    assert executor.execute(
        PlannedAction(
            action=ActionType.DOUBLE_CLICK, target_rect=Rect(left=10, top=10, right=50, bottom=50)
        )
    ).success
    assert backend.events[-1]["clicks"] == 2

    assert executor.execute(
        PlannedAction(
            action=ActionType.TYPE,
            target_rect=Rect(left=100, top=100, right=400, bottom=140),
            text="GhostOS",
        )
    ).success
    assert backend.events[-2]["op"] == "click"
    assert backend.events[-1]["op"] == "type_text"

    assert executor.execute(PlannedAction(action=ActionType.HOTKEY, keys=["ctrl", "s"])).success
    assert backend.events[-1]["keys"] == ["ctrl", "s"]

    assert executor.execute(PlannedAction(action=ActionType.SCROLL, scroll_delta=-240)).success
    assert backend.events[-1]["delta"] == -240

    assert executor.execute(
        PlannedAction(action=ActionType.FOCUS_WINDOW, window_title="Notepad")
    ).success
    assert backend.events[-1]["title"] == "Notepad"


def test_executor_rejects_out_of_bounds_and_zero_area_rects() -> None:
    backend = DryRunInputBackend()
    executor = ActionExecutor(
        backend=backend,
        bounds=VirtualDesktopBounds(0, 0, 1920, 1080),
        dry_run=True,
    )
    oob = executor.execute(
        PlannedAction(
            action=ActionType.CLICK, target_rect=Rect(left=2000, top=100, right=2100, bottom=140)
        )
    )
    assert oob.success is False
    assert oob.error_code is not None and oob.error_code.startswith("coordinate_out_of_bounds")

    tiny = executor.execute(
        PlannedAction(
            action=ActionType.CLICK, target_rect=Rect(left=100, top=100, right=101, bottom=101)
        )
    )
    assert tiny.success is False
    assert tiny.error_code == "zero_area_target_rect"
    assert backend.events == []


def test_executor_blocks_raw_shell_without_safety_approval_token() -> None:
    backend = DryRunInputBackend()
    approvals = SafetyApprovalRegistry()
    executor = ActionExecutor(backend=backend, approval_registry=approvals, dry_run=True)

    # Blocked without token
    blocked = executor.execute(
        PlannedAction(
            action=ActionType.OPEN_APP,
            app_name="powershell.exe",
            app_args=["-Command", "Get-ChildItem"],
        )
    )
    assert blocked.success is False
    assert blocked.error_code == "safety_gate_approval_required"
    assert backend.events == []

    # Chaining metacharacters are ALWAYS blocked
    chained = executor.execute(
        PlannedAction(action=ActionType.OPEN_APP, app_name="notepad.exe && whoami")
    )
    assert chained.success is False
    assert chained.error_code == "shell_metacharacters_blocked"

    # Allowed ONCE with valid single-use SafetyApprovalRegistry token
    token = approvals.issue()
    approved = executor.execute(
        PlannedAction(
            action=ActionType.OPEN_APP,
            app_name="powershell.exe",
            app_args=["-Command", "Get-ChildItem"],
            safety_approval_token=token,
        )
    )
    assert approved.success is True
    assert len(backend.events) == 1

    # Replaying the same token is rejected
    replay = executor.execute(
        PlannedAction(
            action=ActionType.OPEN_APP,
            app_name="powershell.exe",
            app_args=["-Command", "Get-ChildItem"],
            safety_approval_token=token,
        )
    )
    assert replay.success is False
    assert replay.error_code == "safety_gate_approval_required"
