"""Pre/post action screen diff verifier & selective zero-token recovery planner."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from ghost_os.schemas import (
    ActionType,
    CompactElement,
    CompactScreenState,
    ExecutionResult,
    PlannedAction,
)


class RecoveryStrategy(StrEnum):
    """Selective recovery action chosen when post-action verification detects a miss."""

    NONE = "none"
    DISMISS_POPUP = "dismiss_popup"
    REFOCUS_WINDOW = "refocus_window"
    RETRY_ACTION = "retry_action"
    SCROLL_INTO_VIEW = "scroll_into_view"
    ESCALATE_VISION = "escalate_vision"
    ABORT_LOOP = "abort_loop"


@dataclass(frozen=True)
class ScreenDiff:
    """Semantic diff between pre-action and post-action CompactScreenState."""

    hash_changed: bool
    structure_changed: bool
    window_changed: bool
    focus_changed: bool
    new_dialog_detected: bool
    added_count: int
    removed_count: int
    value_changed_count: int
    diff_score: float
    before_hash: str
    after_hash: str
    changed_summary: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class VerificationResult:
    """Verification outcome accompanied by selective recovery advice."""

    verified: bool
    diff: ScreenDiff
    strategy: RecoveryStrategy = RecoveryStrategy.NONE
    recovery_action: PlannedAction | None = None
    reason: str = ""
    loop_detected: bool = False


def _element_key(el: CompactElement) -> tuple[str, str, str]:
    return (el.role, el.name, el.aid)


class ActionVerifier:
    """Calculates screen hash/structural diffs and selects minimal recovery on failure."""

    def __init__(self, *, max_consecutive_failures: int = 3) -> None:
        self.max_consecutive_failures = max_consecutive_failures

    def compute_diff(self, before: CompactScreenState, after: CompactScreenState) -> ScreenDiff:
        """Compute deterministic semantic diff between two desktop observations."""
        hash_changed = before.screen_hash != after.screen_hash
        structure_changed = before.structure_hash != after.structure_hash
        window_changed = (
            before.window_title.strip() != after.window_title.strip()
            or before.process_name.strip().lower() != after.process_name.strip().lower()
        )

        before_map: dict[tuple[str, str, str], CompactElement] = {
            _element_key(el): el for el in before.elements
        }
        after_map: dict[tuple[str, str, str], CompactElement] = {
            _element_key(el): el for el in after.elements
        }

        before_keys = set(before_map.keys())
        after_keys = set(after_map.keys())
        added_keys = after_keys - before_keys
        removed_keys = before_keys - after_keys
        common_keys = before_keys & after_keys

        value_changed_count = sum(1 for k in common_keys if before_map[k].val != after_map[k].val)
        before_focused = next((_element_key(el) for el in before.elements if el.focused), None)
        after_focused = next((_element_key(el) for el in after.elements if el.focused), None)
        focus_changed = before_focused != after_focused

        before_has_dialog = any(el.in_dialog or el.role == "dlg" for el in before.elements)
        after_has_dialog = any(el.in_dialog or el.role == "dlg" for el in after.elements)
        new_dialog_detected = (not before_has_dialog) and after_has_dialog

        denom = max(1, len(before_keys | after_keys))
        raw_score = (
            len(added_keys) + len(removed_keys) + value_changed_count + (2 if window_changed else 0)
        ) / float(denom + 2)
        if hash_changed and raw_score == 0.0:
            raw_score = 0.05
        diff_score = round(min(1.0, raw_score), 4)

        summary: list[str] = []
        if window_changed:
            summary.append(f"window:'{before.window_title}'->'{after.window_title}'")
        if added_keys:
            summary.append(f"+{len(added_keys)} els")
        if removed_keys:
            summary.append(f"-{len(removed_keys)} els")
        if value_changed_count:
            summary.append(f"~{value_changed_count} vals")
        if focus_changed:
            summary.append("focus_moved")
        if new_dialog_detected:
            summary.append("new_dialog")

        return ScreenDiff(
            hash_changed=hash_changed,
            structure_changed=structure_changed,
            window_changed=window_changed,
            focus_changed=focus_changed,
            new_dialog_detected=new_dialog_detected,
            added_count=len(added_keys),
            removed_count=len(removed_keys),
            value_changed_count=value_changed_count,
            diff_score=diff_score,
            before_hash=before.screen_hash,
            after_hash=after.screen_hash,
            changed_summary=summary,
        )

    @staticmethod
    def detect_hash_cycle(recent_hashes: list[str]) -> bool:
        """Detect ping-pong loops (A -> B -> A -> B) or stagnant repeats (A -> A -> A -> A)."""
        if len(recent_hashes) >= 4:
            a, b, c, d = recent_hashes[-4:]
            if a == b == c == d:
                return True
            if a == c and b == d and a != b:
                return True
        return False

    def verify(
        self,
        *,
        action: PlannedAction,
        execution: ExecutionResult,
        before: CompactScreenState,
        after: CompactScreenState,
        consecutive_failures: int = 0,
        recent_hashes: list[str] | None = None,
        expected_window_hint: str | None = None,
    ) -> VerificationResult:
        """Verify action outcome and propose targeted selective recovery on failure."""
        diff = self.compute_diff(before, after)
        history = list(recent_hashes or []) + [after.screen_hash]
        loop_detected = self.detect_hash_cycle(history)

        if action.action in {ActionType.WAIT, ActionType.DONE}:
            return VerificationResult(
                verified=execution.success,
                diff=diff,
                strategy=RecoveryStrategy.NONE,
                reason="Non-mutating terminal/wait action succeeded.",
            )

        if not execution.success:
            return self._select_recovery(
                action=action,
                diff=diff,
                before=before,
                after=after,
                consecutive_failures=consecutive_failures + 1,
                loop_detected=loop_detected,
                failure_reason=f"Execution error: {execution.error_code or execution.message}",
                error_code=execution.error_code,
                expected_window_hint=expected_window_hint,
            )

        # Evaluate expected semantic change per action type
        if action.action == ActionType.FOCUS_WINDOW:
            target = (action.window_title or "").strip().lower()
            if target and target in after.window_title.lower():
                return VerificationResult(
                    verified=True,
                    diff=diff,
                    reason=f"Foreground matches '{action.window_title}'.",
                )
            if diff.window_changed or diff.hash_changed:
                return VerificationResult(
                    verified=True,
                    diff=diff,
                    reason="Foreground window transitioned.",
                )

        elif action.action == ActionType.OPEN_APP:
            hint = (
                (action.target_label or action.app_name or "").strip().lower().replace(".exe", "")
            )
            if (
                diff.window_changed
                or diff.hash_changed
                or (
                    hint
                    and (hint in after.window_title.lower() or hint in after.process_name.lower())
                )
            ):
                return VerificationResult(
                    verified=True,
                    diff=diff,
                    reason="Application launch reflected in desktop state.",
                )

        elif action.action == ActionType.TYPE:
            typed = (action.text or "").strip()
            value_present = bool(typed) and any(typed in el.val for el in after.elements)
            if diff.value_changed_count > 0 or value_present or diff.hash_changed:
                return VerificationResult(
                    verified=True,
                    diff=diff,
                    reason="Text input verified via element value / screen hash diff.",
                )

        else:
            # CLICK, DOUBLE_CLICK, RIGHT_CLICK, HOTKEY, SCROLL
            if (
                diff.hash_changed
                or diff.structure_changed
                or diff.window_changed
                or diff.value_changed_count > 0
                or diff.focus_changed
            ):
                return VerificationResult(
                    verified=True,
                    diff=diff,
                    reason=f"Screen changed ({', '.join(diff.changed_summary) or 'hash_diff'}).",
                )

        return self._select_recovery(
            action=action,
            diff=diff,
            before=before,
            after=after,
            consecutive_failures=consecutive_failures + 1,
            loop_detected=loop_detected,
            failure_reason="No observable screen hash or semantic diff after action.",
            error_code=None,
            expected_window_hint=expected_window_hint,
        )

    def _select_recovery(
        self,
        *,
        action: PlannedAction,
        diff: ScreenDiff,
        before: CompactScreenState,
        after: CompactScreenState,
        consecutive_failures: int,
        loop_detected: bool,
        failure_reason: str,
        error_code: str | None,
        expected_window_hint: str | None,
    ) -> VerificationResult:
        if loop_detected or consecutive_failures >= self.max_consecutive_failures:
            return VerificationResult(
                verified=False,
                diff=diff,
                strategy=RecoveryStrategy.ABORT_LOOP,
                reason=f"{failure_reason} Exceeded retry limit or detected state loop.",
                loop_detected=loop_detected,
            )

        if diff.new_dialog_detected:
            return VerificationResult(
                verified=False,
                diff=diff,
                strategy=RecoveryStrategy.DISMISS_POPUP,
                reason=(
                    f"{failure_reason} Unexpected modal dialog appeared; "
                    "invoking popup interceptor."
                ),
            )

        if (
            expected_window_hint
            and after.window_title
            and expected_window_hint.lower() not in after.window_title.lower()
            and action.action not in {ActionType.OPEN_APP, ActionType.FOCUS_WINDOW}
        ):
            refocus = PlannedAction(
                action=ActionType.FOCUS_WINDOW,
                window_title=expected_window_hint,
                target_label=expected_window_hint,
                instruction=f"Re-focus '{expected_window_hint}' after focus drift",
                thought="Selective recovery: foreground drifted away from target window.",
                source="local_recovery",
                confidence=0.9,
            )
            return VerificationResult(
                verified=False,
                diff=diff,
                strategy=RecoveryStrategy.REFOCUS_WINDOW,
                recovery_action=refocus,
                reason=f"{failure_reason} Foreground drifted to '{after.window_title}'.",
            )

        if error_code and error_code.startswith("coordinate_out_of_bounds"):
            scroll_act = PlannedAction(
                action=ActionType.SCROLL,
                scroll_delta=-360,
                instruction="Scroll down to bring offscreen target into viewport",
                thought="Selective recovery: target coordinates were outside desktop bounds.",
                source="local_recovery",
                confidence=0.8,
            )
            return VerificationResult(
                verified=False,
                diff=diff,
                strategy=RecoveryStrategy.SCROLL_INTO_VIEW,
                recovery_action=scroll_act,
                reason=f"{failure_reason} Attempting scroll-into-view.",
            )

        if after.has_canvas_or_webview or after.is_sparse_tree or consecutive_failures >= 2:
            return VerificationResult(
                verified=False,
                diff=diff,
                strategy=RecoveryStrategy.ESCALATE_VISION,
                reason=f"{failure_reason} Escalating to compressed Vision Fallback on next step.",
            )

        # First transient miss: click target again (or click-focus before retrying TYPE)
        retry_action = action.model_copy(
            update={
                "source": "local_recovery",
                "thought": "Selective recovery: retrying action once after zero screen diff.",
            }
        )
        return VerificationResult(
            verified=False,
            diff=diff,
            strategy=RecoveryStrategy.RETRY_ACTION,
            recovery_action=retry_action,
            reason=f"{failure_reason} Retrying action once locally.",
        )
