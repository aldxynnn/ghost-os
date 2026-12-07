"""Zero-token Semantic Skill Replay using UIA selector priority + coordinate fallback."""

from __future__ import annotations

from dataclasses import dataclass

from ghost_os.schemas import (
    ActionType,
    CompactElement,
    CompactScreenState,
    PlannedAction,
    Rect,
)
from ghost_os.skills.models import SkillDefinition, SkillStep

SKILL_STEP_TOKENS_SAVED = 420

_COORDINATE_ACTIONS = frozenset(
    {
        ActionType.CLICK,
        ActionType.DOUBLE_CLICK,
        ActionType.RIGHT_CLICK,
        ActionType.TYPE,
        ActionType.SCROLL,
    }
)


@dataclass(frozen=True)
class SelectorMatch:
    """Outcome of grounding a recorded SkillStep against the live CompactScreenState."""

    element: CompactElement | None
    rect: Rect | None
    strategy: str
    confidence: float


def _rect_from_point(point: tuple[int, int], half_size: int = 16) -> Rect:
    x, y = point
    return Rect(
        left=x - half_size,
        top=y - half_size,
        right=x + half_size,
        bottom=y + half_size,
    )


def resolve_selector(step: SkillStep, state: CompactScreenState) -> SelectorMatch:
    """Resolve a SkillStep's UIA selector against live screen elements with coordinate fallback.

    Priority cascade:
      1. Exact `automation_id` match (prefers same `role` & enabled)
      2. Exact `role` + exact case-insensitive `name` match (prefers matching `in_dialog`)
      3. Exact case-insensitive `name` match
      4. Fuzzy substring `name` match within the same `role`
      5. Stored `fallback_rect`
      6. Stored `fallback_point` (expanded to compact target rect)
    """
    sel = step.selector
    els = state.elements

    if sel is not None and els:
        # 1. Exact AutomationId match (highest resilience across localization/layout shifts)
        if sel.automation_id.strip():
            aid_target = sel.automation_id.strip().lower()
            aid_hits = [el for el in els if el.aid.strip().lower() == aid_target]
            if aid_hits:
                best = sorted(
                    aid_hits,
                    key=lambda el: (
                        not el.enabled,
                        bool(sel.role) and el.role != sel.role,
                        el.in_dialog != sel.in_dialog,
                    ),
                )[0]
                return SelectorMatch(
                    element=best,
                    rect=best.rect,
                    strategy="selector:aid",
                    confidence=0.98,
                )

        name_target = sel.name.strip().lower()
        role_target = sel.role.strip().lower()

        # 2. Exact role + exact name match
        if role_target and name_target:
            exact_rn = [
                el
                for el in els
                if el.role.lower() == role_target and el.name.strip().lower() == name_target
            ]
            if exact_rn:
                best = sorted(
                    exact_rn,
                    key=lambda el: (not el.enabled, el.in_dialog != sel.in_dialog),
                )[0]
                return SelectorMatch(
                    element=best,
                    rect=best.rect,
                    strategy="selector:role+name",
                    confidence=0.95,
                )

        # 3. Exact name match regardless of role
        if name_target:
            exact_name = [el for el in els if el.name.strip().lower() == name_target]
            if exact_name:
                best = sorted(
                    exact_name,
                    key=lambda el: (not el.enabled, el.in_dialog != sel.in_dialog),
                )[0]
                return SelectorMatch(
                    element=best,
                    rect=best.rect,
                    strategy="selector:name",
                    confidence=0.90,
                )

        # 4. Substring/fuzzy name match with same role (or lone role match if name empty)
        if role_target and name_target:
            fuzzy = [
                el
                for el in els
                if el.role.lower() == role_target
                and (name_target in el.name.lower() or el.name.strip().lower() in name_target)
                and el.name.strip()
            ]
            if fuzzy:
                best = sorted(
                    fuzzy,
                    key=lambda el: (
                        not el.enabled,
                        abs(len(el.name.strip()) - len(name_target)),
                    ),
                )[0]
                return SelectorMatch(
                    element=best,
                    rect=best.rect,
                    strategy="selector:fuzzy",
                    confidence=0.82,
                )

    # 5. Coordinate rect fallback
    if step.fallback_rect is not None:
        return SelectorMatch(
            element=None,
            rect=step.fallback_rect,
            strategy="fallback:rect",
            confidence=0.68,
        )

    # 6. Coordinate point fallback
    if step.fallback_point is not None:
        return SelectorMatch(
            element=None,
            rect=_rect_from_point(step.fallback_point),
            strategy="fallback:point",
            confidence=0.62,
        )

    return SelectorMatch(
        element=None,
        rect=None,
        strategy="direct" if step.action not in _COORDINATE_ACTIONS else "unresolved",
        confidence=0.9 if step.action not in _COORDINATE_ACTIONS else 0.0,
    )


def _substitute_args(text: str | None, args_text: str) -> str | None:
    if text is None:
        return None
    if not args_text:
        return text
    return text.replace("{{args}}", args_text).replace("{{input}}", args_text)


class SkillReplayer:
    """Steps deterministically through a recorded SkillDefinition with zero LLM calls."""

    def __init__(self, skill: SkillDefinition, *, args_text: str = "") -> None:
        self.skill = skill
        self.args_text = args_text.strip()
        self._cursor = 0

    @property
    def total_steps(self) -> int:
        return len(self.skill.steps)

    @property
    def current_index(self) -> int:
        return self._cursor

    @property
    def is_finished(self) -> bool:
        return self._cursor >= len(self.skill.steps)

    def next_action(
        self, state: CompactScreenState
    ) -> tuple[PlannedAction, SelectorMatch, SkillStep | None]:
        """Resolve and advance to the next step; returns DONE once all steps complete."""
        if self.is_finished:
            done_action = PlannedAction(
                action=ActionType.DONE,
                instruction=(
                    f"Skill /{self.skill.slug} selesai ({self.total_steps} langkah · 0 token LLM)."
                ),
                thought=f"Completed semantic skill '{self.skill.name}'.",
                source="local_skill",
                confidence=1.0,
            )
            return (
                done_action,
                SelectorMatch(element=None, rect=None, strategy="done", confidence=1.0),
                None,
            )

        step = self.skill.steps[self._cursor]
        self._cursor += 1
        match = resolve_selector(step, state)

        label = (
            step.target_label
            or (match.element.name if match.element is not None else "")
            or step.app_name
            or step.action.value
        )
        instruction = step.instruction or f"/{self.skill.slug} · {step.action.value} {label}"
        planned = PlannedAction(
            action=step.action,
            target_ref=match.element.ref if match.element is not None else None,
            target_rect=match.rect,
            target_label=label[:200],
            text=_substitute_args(step.text, self.args_text),
            keys=list(step.keys),
            scroll_delta=step.scroll_delta,
            app_name=step.app_name,
            app_args=list(step.app_args),
            window_title=step.window_title,
            wait_ms=step.wait_ms,
            instruction=instruction[:320],
            thought=(
                f"Replaying /{self.skill.slug} step {step.index}/{self.total_steps} "
                f"via {match.strategy}."
            ),
            source="local_skill",
            confidence=match.confidence,
        )
        return planned, match, step
