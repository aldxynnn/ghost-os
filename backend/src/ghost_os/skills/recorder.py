"""Semantic Skill Recorder capturing UIA selectors + coordinate fallbacks."""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable

from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.observer.uia_observer import ObserverProtocol
from ghost_os.schemas import (
    ActionType,
    CompactScreenState,
    PlannedAction,
    Rect,
    utc_now_iso,
)
from ghost_os.skills.models import (
    RecordingStatus,
    SkillDefinition,
    SkillStep,
    UIASelector,
    build_selector_from_element,
    build_skill_step_from_action,
    find_element_at_point,
    slugify_skill_name,
)
from ghost_os.skills.storage import SkillStorage

logger = logging.getLogger(__name__)


class SkillRecorder:
    """Records user or agent actions into semantic UIA + coordinate-fallback SkillDefinitions."""

    def __init__(
        self,
        storage: SkillStorage,
        *,
        observer_factory: Callable[[], ObserverProtocol] | None = None,
        serializer: CompactSerializer | None = None,
    ) -> None:
        self.storage = storage
        self._observer_factory = observer_factory
        self._serializer = serializer or CompactSerializer()
        self._lock = threading.RLock()

        self._recording = False
        self._watch_os = False
        self._name = ""
        self._slug = ""
        self._description = ""
        self._tags: list[str] = []
        self._started_at: str | None = None
        self._steps: list[SkillStep] = []

        self._watch_stop = threading.Event()
        self._watch_thread: threading.Thread | None = None

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    def status(self) -> RecordingStatus:
        with self._lock:
            return RecordingStatus(
                recording=self._recording,
                watch_os=self._watch_os,
                name=self._name,
                slug=self._slug,
                description=self._description,
                tags=list(self._tags),
                started_at=self._started_at,
                step_count=len(self._steps),
                steps=list(self._steps),
            )

    def start(
        self,
        name: str,
        *,
        slug: str | None = None,
        description: str = "",
        tags: list[str] | None = None,
        watch_os: bool = False,
    ) -> RecordingStatus:
        """Begin a new skill recording session."""
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValueError("Skill name must not be empty.")
        resolved_slug = slugify_skill_name(slug or cleaned_name)

        with self._lock:
            if self._recording:
                raise RuntimeError(
                    f"Already recording skill '{self._slug}'. Stop or cancel it first."
                )
            self._recording = True
            self._watch_os = bool(watch_os and sys.platform == "win32")
            self._name = cleaned_name[:120]
            self._slug = resolved_slug
            self._description = description.strip()[:400]
            self._tags = [t.strip().lower()[:32] for t in (tags or []) if t.strip()][:12]
            self._started_at = utc_now_iso()
            self._steps = []

            if self._watch_os and self._observer_factory is not None:
                self._start_win32_pointer_watcher()

            return self.status()

    def record_action(
        self,
        action: PlannedAction,
        state: CompactScreenState | None = None,
        *,
        point: tuple[int, int] | None = None,
    ) -> SkillStep | None:
        """Capture an action (user or agent executed) when recording is active."""
        if action.action == ActionType.DONE:
            return None
        with self._lock:
            if not self._recording:
                return None
            step = build_skill_step_from_action(
                index=len(self._steps) + 1,
                action=action,
                state=state,
                point=point,
            )
            self._steps.append(step)
            return step

    def record_manual_step(
        self,
        *,
        action: ActionType,
        target_label: str = "",
        target_ref: str | None = None,
        selector: UIASelector | None = None,
        fallback_rect: Rect | None = None,
        fallback_point: tuple[int, int] | None = None,
        text: str | None = None,
        keys: list[str] | None = None,
        scroll_delta: int = 0,
        app_name: str | None = None,
        app_args: list[str] | None = None,
        window_title: str | None = None,
        wait_ms: int = 250,
        instruction: str = "",
        state: CompactScreenState | None = None,
    ) -> SkillStep:
        """Append an explicit or UIA-resolved step to the active recording."""
        with self._lock:
            if not self._recording:
                raise RuntimeError("No active skill recording session.")

            resolved_selector = selector
            resolved_rect = fallback_rect
            resolved_point = fallback_point
            resolved_label = target_label.strip()
            safe_text = text

            if state is not None and resolved_selector is None:
                el = state.find_by_ref(target_ref)
                if el is None and fallback_point is not None:
                    el = find_element_at_point(state, fallback_point)
                if el is None and fallback_rect is not None:
                    el = find_element_at_point(state, fallback_rect.center)
                if el is not None:
                    resolved_selector = build_selector_from_element(el, state)
                    resolved_rect = resolved_rect or el.rect
                    resolved_point = resolved_point or el.rect.center
                    resolved_label = resolved_label or el.name or el.role
                    if el.password and safe_text:
                        safe_text = "{{input}}"

            if resolved_selector is None and resolved_label:
                resolved_selector = UIASelector(
                    name=resolved_label[:256],
                    window_title=(window_title or (state.window_title if state else ""))[:256],
                    process_name=(state.process_name if state else "")[:128],
                )
            if resolved_point is None and resolved_rect is not None:
                resolved_point = resolved_rect.center

            default_instr = (
                f"{action.value.replace('_', ' ').title()} "
                f"{resolved_label or app_name or ''}"
            ).strip()
            step = SkillStep(
                index=len(self._steps) + 1,
                action=action,
                selector=(
                    resolved_selector
                    if (resolved_selector and not resolved_selector.is_empty())
                    else None
                ),
                fallback_rect=resolved_rect,
                fallback_point=resolved_point,
                target_label=resolved_label[:200],
                text=safe_text,
                keys=list(keys or []),
                scroll_delta=scroll_delta,
                app_name=app_name,
                app_args=list(app_args or []),
                window_title=window_title or (state.window_title if state else None),
                wait_ms=wait_ms,
                instruction=(instruction.strip() or default_instr)[:320],
            )
            self._steps.append(step)
            return step

    def capture_focused_element(
        self,
        observer: ObserverProtocol,
        *,
        action: ActionType = ActionType.CLICK,
        text: str | None = None,
    ) -> SkillStep:
        """Inspect the active window via UIA and capture the currently focused element."""
        snapshot = observer.capture()
        state = self._serializer.serialize(snapshot)
        focused = next((el for el in state.elements if el.focused), None)
        if focused is None and state.elements:
            focused = next(
                (el for el in state.elements if el.enabled and el.role in {"edit", "btn", "doc"}),
                state.elements[0],
            )
        if focused is None:
            return self.record_manual_step(
                action=action,
                target_label=state.window_title or "Active Window",
                fallback_rect=state.window_rect,
                text=text,
                state=state,
            )
        return self.record_manual_step(
            action=action,
            target_ref=focused.ref,
            target_label=focused.name or focused.role,
            fallback_rect=focused.rect,
            fallback_point=focused.rect.center,
            text=text,
            state=state,
        )

    def capture_pointer_click(
        self,
        point: tuple[int, int],
        state: CompactScreenState,
        *,
        action: ActionType = ActionType.CLICK,
    ) -> SkillStep:
        """Capture a screen coordinate click by hit-testing UIA controls at `point`."""
        hit = find_element_at_point(state, point)
        label = (hit.name or hit.role) if hit is not None else f"Point ({point[0]}, {point[1]})"
        return self.record_manual_step(
            action=action,
            target_ref=hit.ref if hit is not None else None,
            target_label=label,
            fallback_rect=hit.rect if hit is not None else None,
            fallback_point=point,
            state=state,
        )

    def undo_last_step(self) -> RecordingStatus:
        with self._lock:
            if self._steps:
                self._steps.pop()
            return self.status()

    def stop(self, *, save: bool = True) -> SkillDefinition | None:
        """Stop recording and optionally persist the SkillDefinition JSON to disk."""
        self._stop_win32_pointer_watcher()
        with self._lock:
            if not self._recording:
                return None
            saved: SkillDefinition | None = None
            if save:
                if not self._steps:
                    raise ValueError("Cannot save an empty skill. Record at least one step first.")
                skill = SkillDefinition(
                    slug=self._slug,
                    name=self._name,
                    description=self._description,
                    tags=list(self._tags),
                    steps=list(self._steps),
                )
                saved = self.storage.save_skill(skill)
            self._reset_locked()
            return saved

    def cancel(self) -> None:
        """Abort recording without writing to disk."""
        self._stop_win32_pointer_watcher()
        with self._lock:
            self._reset_locked()

    def save_from_steps(
        self,
        *,
        name: str,
        steps: list[SkillStep],
        slug: str | None = None,
        description: str = "",
        tags: list[str] | None = None,
        source_prompt: str = "",
    ) -> SkillDefinition:
        """Persist a reusable skill from an existing list of recorded session steps."""
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValueError("Skill name must not be empty.")
        if not steps:
            raise ValueError("At least one step is required to save a skill.")
        resolved_slug = slugify_skill_name(slug or cleaned_name)
        skill = SkillDefinition(
            slug=resolved_slug,
            name=cleaned_name[:120],
            description=description.strip()[:400],
            tags=list(tags or []),
            steps=steps,
            source_prompt=source_prompt[:500],
        )
        return self.storage.save_skill(skill)

    def _reset_locked(self) -> None:
        self._recording = False
        self._watch_os = False
        self._name = ""
        self._slug = ""
        self._description = ""
        self._tags = []
        self._started_at = None
        self._steps = []

    def _start_win32_pointer_watcher(self) -> None:  # pragma: no cover - live Windows UI hook
        if sys.platform != "win32" or self._observer_factory is None:
            return
        self._watch_stop.clear()
        factory = self._observer_factory

        def _loop() -> None:
            import ctypes

            class _POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            user32 = ctypes.windll.user32
            vk_lbutton = 0x01
            was_down = False
            last_capture_ts = 0.0

            while not self._watch_stop.is_set() and self.is_recording:
                is_down = bool(user32.GetAsyncKeyState(vk_lbutton) & 0x8000)
                now = time.monotonic()
                if is_down and not was_down and (now - last_capture_ts) > 0.35:
                    pt = _POINT()
                    if user32.GetCursorPos(ctypes.byref(pt)):
                        try:
                            obs = factory()
                            snap = obs.capture()
                            # Skip clicks inside GhostOS's own HUD window
                            if "ghostos" not in (snap.window_title or "").lower():
                                state = self._serializer.serialize(snap)
                                self.capture_pointer_click((int(pt.x), int(pt.y)), state)
                                last_capture_ts = now
                        except Exception as exc:
                            logger.debug("OS click capture skipped: %s", exc)
                was_down = is_down
                time.sleep(0.05)

        self._watch_thread = threading.Thread(
            target=_loop, name="ghost-skill-watcher", daemon=True
        )
        self._watch_thread.start()

    def _stop_win32_pointer_watcher(self) -> None:
        self._watch_stop.set()
        thread = self._watch_thread
        self._watch_thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=0.5)
