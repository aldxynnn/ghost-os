"""Dual-mode orchestrator (`AUTO_ACT` & `COPILOT_AR`) with zero-token recovery and Safety Gate."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Literal

from ghost_os.config import GhostSettings
from ghost_os.executor.action_executor import ActionExecutor
from ghost_os.history import SessionRecord, SessionStepSnapshot
from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.observer.uia_observer import (
    MockObserver,
    ObserverProtocol,
    build_demo_desktop_snapshot,
)
from ghost_os.observer.vision_capture import VisionCapture, needs_vision_fallback
from ghost_os.planner.base import PlannerProtocol, PlanRequest
from ghost_os.planner.llm_planner import PlannerError
from ghost_os.recovery.action_verifier import ActionVerifier, RecoveryStrategy
from ghost_os.recovery.local_popup_interceptor import LocalPopupInterceptor
from ghost_os.recovery.start_state_normalizer import StartStateNormalizer
from ghost_os.safety.safety_guard import SafetyGuard
from ghost_os.schemas import (
    ActionType,
    AgentMode,
    AgentPhase,
    CompactScreenState,
    HighlightPayload,
    PlannedAction,
    Rect,
    RuntimeMetrics,
    SafetyPromptPayload,
    StateEventMessage,
    StepTraceEntry,
    TraceEventMessage,
    new_id,
    utc_now_iso,
)
from ghost_os.skills.models import SkillDefinition, SkillStep, build_skill_step_from_action
from ghost_os.skills.recorder import SkillRecorder
from ghost_os.skills.replay import SKILL_STEP_TOKENS_SAVED, SkillReplayer

logger = logging.getLogger(__name__)

StateCallback = Callable[[StateEventMessage], Awaitable[None]]
TraceCallback = Callable[[TraceEventMessage], Awaitable[None]]
SessionCallback = Callable[[SessionRecord], Awaitable[None]]

_ACTION_BADGES: dict[ActionType, str] = {
    ActionType.CLICK: "CLICK",
    ActionType.DOUBLE_CLICK: "DBL-CLICK",
    ActionType.RIGHT_CLICK: "R-CLICK",
    ActionType.TYPE: "TYPE",
    ActionType.HOTKEY: "HOTKEY",
    ActionType.SCROLL: "SCROLL",
    ActionType.OPEN_APP: "OPEN APP",
    ActionType.FOCUS_WINDOW: "FOCUS",
    ActionType.WAIT: "WAIT",
    ActionType.DONE: "DONE",
}


def action_badge_label(action: ActionType | None) -> str:
    """Return a concise uppercase Ghost Cursor badge label for an ActionType."""
    if action is None:
        return ""
    return _ACTION_BADGES.get(action, action.value.upper())


@dataclass
class RunSummary:
    """Final record produced when an orchestrator session ends."""

    run_id: str
    mode: AgentMode
    final_phase: AgentPhase
    status_text: str
    steps_executed: int
    metrics: RuntimeMetrics
    trace: list[StepTraceEntry] = field(default_factory=list)
    highlights_emitted: list[HighlightPayload] = field(default_factory=list)
    replan_prompts: list[str] = field(default_factory=list)
    skill_slug: str | None = None
    recorded_skill_steps: list[SkillStep] = field(default_factory=list)
    session_record: SessionRecord | None = None


class AgentOrchestrator:
    """Executes Observe -> Fast Local -> Plan -> Safety Check -> Act/Guide -> Verify loops."""

    def __init__(
        self,
        *,
        settings: GhostSettings,
        observer: ObserverProtocol,
        serializer: CompactSerializer,
        executor: ActionExecutor,
        planner: PlannerProtocol,
        safety_guard: SafetyGuard,
        normalizer: StartStateNormalizer | None = None,
        popup_interceptor: LocalPopupInterceptor | None = None,
        verifier: ActionVerifier | None = None,
        vision_capture: VisionCapture | None = None,
        on_state: StateCallback | None = None,
        on_trace: TraceCallback | None = None,
        on_session_complete: SessionCallback | None = None,
        skill_recorder: SkillRecorder | None = None,
        stop_on_safety_reject: bool = True,
        enable_mock_state_sim: bool = True,
    ) -> None:
        self.settings = settings
        self.observer = observer
        self.serializer = serializer
        self.executor = executor
        self.planner = planner
        self.safety_guard = safety_guard
        self.normalizer = normalizer or StartStateNormalizer()
        self.popup_interceptor = popup_interceptor or LocalPopupInterceptor()
        self.verifier = verifier or ActionVerifier()
        self.vision_capture = vision_capture or VisionCapture(
            max_width=settings.vision_max_width,
            quality=settings.vision_quality,
        )
        self.on_state = on_state
        self.on_trace = on_trace
        self.on_session_complete = on_session_complete
        self.skill_recorder = skill_recorder
        self.stop_on_safety_reject = stop_on_safety_reject
        self.enable_mock_state_sim = enable_mock_state_sim

        # Live runtime synchronization primitives
        self._stop_event = asyncio.Event()
        self._replan_event = asyncio.Event()
        self._pending_replan: tuple[str, Literal["voice", "text"]] | None = None

        self._safety_event = asyncio.Event()
        self._pending_confirmation_id: str | None = None
        self._safety_decision: Literal["approve", "reject", "replan"] | None = None

        self._copilot_event = asyncio.Event()
        self._copilot_waiting = False
        self._copilot_signal: Literal["next", "skip", "complete", "replan"] = "next"

        self._active = False
        self._current_state = StateEventMessage(config=settings.public_summary())

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def current_state(self) -> StateEventMessage:
        return self._current_state.model_copy(update={"config": self.settings.public_summary()})

    def emergency_stop(self, reason: str = "user_hotkey_esc") -> bool:
        """Immediate kill switch (`Esc`): unblocks all waits and stops execution."""
        was_active = self._active
        self._stop_event.set()
        self._pending_replan = None
        self._replan_event.set()
        self._safety_decision = "reject"
        self._safety_event.set()
        self._copilot_signal = "complete"
        self._copilot_waiting = False
        self._copilot_event.set()
        self.safety_guard.approvals.clear()
        logger.warning("Emergency stop triggered (reason=%s, was_active=%s)", reason, was_active)
        return was_active

    def request_replan(
        self, instruction: str, *, source: Literal["voice", "text"] = "voice"
    ) -> bool:
        """Inject a mid-flight user directive (`Alt+V` voice/text) without restarting the run."""
        cleaned = instruction.strip()
        if not self._active or not cleaned:
            return False
        self._pending_replan = (cleaned, source)
        self._replan_event.set()
        if self._pending_confirmation_id is not None:
            self._safety_decision = "replan"
            self._safety_event.set()
        if self._copilot_waiting:
            self._copilot_signal = "replan"
            self._copilot_event.set()
        logger.info("Mid-flight replan queued (source=%s, len=%d)", source, len(cleaned))
        return True

    def submit_safety_decision(
        self, confirmation_id: str, decision: Literal["approve", "reject"]
    ) -> bool:
        """Resolve a pending SAFETY_PAUSE prompt from the HUD."""
        if not self._pending_confirmation_id or confirmation_id != self._pending_confirmation_id:
            return False
        self._safety_decision = decision
        self._safety_event.set()
        return True

    def advance_copilot(self, action: Literal["next", "skip", "complete"] = "next") -> bool:
        """Advance or finish a Co-Pilot AR highlighted step."""
        if not self._active or not self._copilot_waiting:
            return False
        self._copilot_signal = action
        self._copilot_event.set()
        return True

    async def run(
        self,
        prompt: str,
        *,
        mode: AgentMode = AgentMode.AUTO_ACT,
        max_steps: int | None = None,
        skill: SkillDefinition | None = None,
        skill_args: str = "",
    ) -> RunSummary:
        """Run a full task session until DONE, safety rejection, stop, error, or max_steps."""
        if self._active:
            raise RuntimeError(
                "An agent session is already running. Stop it before starting a new one."
            )

        run_id = new_id("run")
        started_at = utc_now_iso()
        run_started_perf = time.perf_counter()
        default_limit = (
            max(self.settings.max_steps, len(skill.steps) + 2)
            if skill is not None
            else self.settings.max_steps
        )
        limit = max_steps or default_limit
        metrics = RuntimeMetrics()
        trace: list[StepTraceEntry] = []
        highlights: list[HighlightPayload] = []
        timeline: list[SessionStepSnapshot] = []
        recorded_skill_steps: list[SkillStep] = []
        replan_prompts: list[str] = []
        history: list[str] = []
        recent_hashes: list[str] = []
        active_prompt = prompt
        active_skill_slug = skill.slug if skill is not None else None
        replayer = SkillReplayer(skill, args_text=skill_args) if skill is not None else None

        self._active = True
        self._stop_event.clear()
        self._replan_event.clear()
        self._pending_replan = None
        self._safety_event.clear()
        self._copilot_event.clear()
        self._pending_confirmation_id = None
        self._safety_decision = None

        normalizer_attempted = False
        consecutive_failures = 0
        force_vision_next = False
        last_feedback = ""
        expected_window_hint: str | None = None
        pending_recovery_action: PlannedAction | None = None
        prev_action_rect: Rect | None = None
        action_seq = 0
        final_phase = AgentPhase.COMPLETED
        final_status = "Task complete."

        # If running offline demo with MockObserver, keep live simulated Notepad progression ready
        mock_sim_state = self._init_mock_simulation(prompt)

        def record_snapshot(
            entry: StepTraceEntry,
            *,
            action: ActionType | None = None,
            target_label: str = "",
            target_rect: Rect | None = None,
            prev_rect: Rect | None = None,
            window_title: str = "",
            thumbnail_data_url: str | None = None,
        ) -> None:
            timeline.append(
                SessionStepSnapshot(
                    index=len(timeline),
                    step=entry.step,
                    phase=entry.phase,
                    title=entry.title,
                    detail=entry.detail,
                    source=entry.source,
                    action=action,
                    target_label=target_label,
                    target_rect=target_rect,
                    prev_rect=prev_rect,
                    window_title=window_title,
                    tokens_used=entry.tokens_used,
                    tokens_saved_estimate=entry.tokens_saved_estimate,
                    verified=entry.verified,
                    duration_ms=entry.duration_ms,
                    timestamp=entry.timestamp,
                    thumbnail_data_url=thumbnail_data_url,
                )
            )

        async def emit_state(
            phase: AgentPhase,
            status_text: str,
            *,
            step: int,
            active: bool = True,
            highlight: HighlightPayload | None = None,
            safety_prompt: SafetyPromptPayload | None = None,
        ) -> None:
            hl = highlight if highlight is not None else HighlightPayload(visible=False)
            if hl.visible:
                highlights.append(hl)
            event = StateEventMessage(
                run_id=run_id,
                active=active,
                mode=mode,
                phase=phase,
                prompt=active_prompt,
                step=step,
                max_steps=limit,
                status_text=status_text,
                skill_slug=active_skill_slug,
                replan_count=len(replan_prompts),
                highlight=hl,
                safety_prompt=safety_prompt,
                metrics=metrics.model_copy(),
                config=self.settings.public_summary(),
            )
            self._current_state = event
            if self.on_state is not None:
                await self.on_state(event)

        async def emit_trace(
            entry: StepTraceEntry,
            *,
            action: ActionType | None = None,
            target_label: str = "",
            target_rect: Rect | None = None,
            prev_rect: Rect | None = None,
            window_title: str = "",
            thumbnail_data_url: str | None = None,
        ) -> None:
            trace.append(entry)
            record_snapshot(
                entry,
                action=action,
                target_label=target_label,
                target_rect=target_rect,
                prev_rect=prev_rect,
                window_title=window_title,
                thumbnail_data_url=thumbnail_data_url,
            )
            if self.on_trace is not None:
                await self.on_trace(TraceEventMessage(run_id=run_id, entry=entry))

        async def consume_pending_replan(current_step: int) -> bool:
            nonlocal active_prompt, last_feedback, pending_recovery_action
            nonlocal consecutive_failures, replayer, active_skill_slug
            pending = self._pending_replan
            if pending is None:
                return False
            self._pending_replan = None
            self._replan_event.clear()
            new_instruction, src = pending
            previous_goal = active_prompt
            active_prompt = new_instruction
            replan_prompts.append(new_instruction)
            # Mid-flight interrupt exits static skill playback so the planner adapts dynamically
            if replayer is not None:
                replayer = None
                active_skill_slug = None
            pending_recovery_action = None
            consecutive_failures = 0
            history.append(f"Replan({src}): {new_instruction}")
            last_feedback = (
                f"Mid-flight user directive ({src}): {new_instruction}. "
                f"Previous goal was: {previous_goal}. Adapt immediately without restarting."
            )
            label_prefix = "Voice Interrupt" if src == "voice" else "Mid-Flight Interrupt"
            await emit_state(
                AgentPhase.AI_PLANNING,
                f"Replanning ({src}): {new_instruction}",
                step=current_step,
            )
            await emit_trace(
                StepTraceEntry(
                    step=current_step,
                    phase=AgentPhase.AI_PLANNING,
                    title=f"{label_prefix} · Replan",
                    detail=new_instruction,
                    source="user",
                )
            )
            return True

        session_record: SessionRecord | None = None
        try:
            step = 0
            while step < limit:
                if self._stop_event.is_set():
                    final_phase = AgentPhase.STOPPED
                    final_status = "Halted by Emergency Stop (Esc)."
                    break

                step += 1
                metrics.total_steps = step

                await consume_pending_replan(step)

                # ── PHASE 1: OBSERVE ─────────────────────────────────────────
                await emit_state(
                    AgentPhase.OBSERVING,
                    "Reading Accessibility Tree…",
                    step=step,
                )
                obs_start = time.perf_counter()
                state = await self._observe_compact()
                obs_ms = round((time.perf_counter() - obs_start) * 1000.0, 2)
                recent_hashes.append(state.screen_hash)

                if expected_window_hint is None and state.window_title:
                    expected_window_hint = state.window_title

                # ── PHASE 2: FAST LOCAL (Skill Replay + Zero-Token Reliability) ──
                chosen_action: PlannedAction | None = None
                if pending_recovery_action is not None:
                    chosen_action = pending_recovery_action
                    pending_recovery_action = None
                    await emit_state(
                        AgentPhase.FAST_LOCAL,
                        chosen_action.instruction or "Applying local selective recovery…",
                        step=step,
                    )
                elif replayer is not None:
                    # Intercept benign non-sensitive popups before replaying a skill step
                    if self.settings.enable_local_popup_interceptor:
                        popup = self.popup_interceptor.inspect(state)
                        if popup.intercepted and popup.action is not None:
                            metrics.local_zero_token_actions += 1
                            metrics.tokens_saved_estimate += popup.tokens_saved_estimate
                            chosen_action = popup.action
                            await emit_state(
                                AgentPhase.FAST_LOCAL,
                                popup.reason,
                                step=step,
                            )
                            await emit_trace(
                                StepTraceEntry(
                                    step=step,
                                    phase=AgentPhase.FAST_LOCAL,
                                    title=f"Popup Intercept ({popup.category})",
                                    detail=popup.reason,
                                    source="local",
                                    tokens_used=0,
                                    tokens_saved_estimate=popup.tokens_saved_estimate,
                                    duration_ms=obs_ms,
                                ),
                                action=popup.action.action,
                                target_label=popup.action.target_label,
                                target_rect=popup.action.target_rect,
                                prev_rect=prev_action_rect,
                                window_title=state.window_title,
                            )
                    if chosen_action is None:
                        skill_action, sel_match, _raw_step = replayer.next_action(state)
                        chosen_action = skill_action
                        if skill_action.action != ActionType.DONE:
                            metrics.local_zero_token_actions += 1
                            metrics.tokens_saved_estimate += SKILL_STEP_TOKENS_SAVED
                            await emit_state(
                                AgentPhase.FAST_LOCAL,
                                f"/{replayer.skill.slug} · {skill_action.instruction}",
                                step=step,
                            )
                            skill_target = (
                                skill_action.target_label or skill_action.app_name or "step"
                            )
                            await emit_trace(
                                StepTraceEntry(
                                    step=step,
                                    phase=AgentPhase.FAST_LOCAL,
                                    title=f"Skill /{replayer.skill.slug} ({sel_match.strategy})",
                                    detail=(
                                        f"{action_badge_label(skill_action.action)} → "
                                        f"{skill_target}"
                                    ),
                                    source="skill",
                                    tokens_used=0,
                                    tokens_saved_estimate=SKILL_STEP_TOKENS_SAVED,
                                    duration_ms=obs_ms,
                                ),
                                action=skill_action.action,
                                target_label=skill_action.target_label,
                                target_rect=skill_action.target_rect,
                                prev_rect=prev_action_rect,
                                window_title=state.window_title,
                            )
                else:
                    local_action, local_meta = await self._run_fast_local(
                        prompt=active_prompt,
                        state=state,
                        mode=mode,
                        step=step,
                        normalizer_attempted=normalizer_attempted,
                        metrics=metrics,
                    )
                    if local_meta.get("normalizer_checked"):
                        normalizer_attempted = True
                    if local_meta.get("target_app_hint"):
                        expected_window_hint = str(local_meta["target_app_hint"])
                    if local_action is not None:
                        chosen_action = local_action
                        await emit_state(
                            AgentPhase.FAST_LOCAL,
                            str(local_meta.get("status_text") or chosen_action.instruction),
                            step=step,
                        )
                        await emit_trace(
                            StepTraceEntry(
                                step=step,
                                phase=AgentPhase.FAST_LOCAL,
                                title=str(local_meta.get("title") or "Fast Local"),
                                detail=str(local_meta.get("status_text") or ""),
                                source="local",
                                tokens_used=0,
                                tokens_saved_estimate=int(local_meta.get("tokens_saved", 0)),
                                duration_ms=obs_ms,
                            ),
                            action=chosen_action.action,
                            target_label=chosen_action.target_label,
                            target_rect=chosen_action.target_rect,
                            prev_rect=prev_action_rect,
                            window_title=state.window_title,
                        )

                # ── PHASE 3: AI PLANNING (with conditional Vision Fallback) ──
                if chosen_action is None:
                    await consume_pending_replan(step)
                    vision_frame = None
                    if self.settings.enable_vision_fallback:
                        should_vision, vision_reason = needs_vision_fallback(
                            state, consecutive_no_change=consecutive_failures
                        )
                        if force_vision_next and not should_vision:
                            should_vision = True
                            vision_reason = "verifier_escalation"
                        if should_vision:
                            vision_frame = await asyncio.to_thread(
                                self.vision_capture.capture,
                                state.window_rect,
                                reason=vision_reason,
                            )
                            if vision_frame is not None:
                                metrics.vision_fallbacks += 1
                    force_vision_next = False

                    plan_label = (
                        "Planning with Vision Fallback…"
                        if vision_frame is not None
                        else "Planning next precision step…"
                    )
                    await emit_state(AgentPhase.AI_PLANNING, plan_label, step=step)

                    try:
                        plan_res = await self.planner.plan(
                            PlanRequest(
                                prompt=active_prompt,
                                mode=mode,
                                step=step,
                                max_steps=limit,
                                state=state,
                                history=history,
                                last_feedback=last_feedback,
                                vision_frame=vision_frame,
                            )
                        )
                    except PlannerError as exc:
                        final_phase = AgentPhase.ERROR
                        final_status = str(exc)
                        await emit_trace(
                            StepTraceEntry(
                                step=step,
                                phase=AgentPhase.ERROR,
                                title="Planner Error",
                                detail=str(exc),
                                source="system",
                            ),
                            window_title=state.window_title,
                        )
                        break

                    metrics.llm_calls += 1
                    metrics.tokens_used += plan_res.tokens_used
                    chosen_action = self._ground_action_rect(plan_res.action, state)
                    last_feedback = ""

                    thumb_url = (
                        f"data:{vision_frame.mime_type};base64,{vision_frame.base64_data}"
                        if (
                            vision_frame is not None
                            and self.settings.capture_history_thumbnails
                            and vision_frame.byte_size <= 48_000
                        )
                        else None
                    )
                    await emit_trace(
                        StepTraceEntry(
                            step=step,
                            phase=AgentPhase.AI_PLANNING,
                            title=f"Plan: {chosen_action.action.value}",
                            detail=chosen_action.instruction or chosen_action.target_label,
                            source="mock" if chosen_action.source == "mock" else "llm",
                            tokens_used=plan_res.tokens_used,
                            duration_ms=plan_res.latency_ms,
                        ),
                        action=chosen_action.action,
                        target_label=chosen_action.target_label,
                        target_rect=chosen_action.target_rect,
                        prev_rect=prev_action_rect,
                        window_title=state.window_title,
                        thumbnail_data_url=thumb_url,
                    )

                if self._stop_event.is_set():
                    final_phase = AgentPhase.STOPPED
                    final_status = "Halted by Emergency Stop (Esc)."
                    break

                # If user interrupted via voice/text while planning, skip stale action & replan
                if self._pending_replan is not None:
                    continue

                # Terminal DONE check
                if chosen_action.action == ActionType.DONE:
                    final_phase = AgentPhase.COMPLETED
                    final_status = chosen_action.instruction or "Task completed cleanly."
                    await emit_trace(
                        StepTraceEntry(
                            step=step,
                            phase=AgentPhase.COMPLETED,
                            title="Completed",
                            detail=final_status,
                            source="skill" if chosen_action.source == "local_skill" else "system",
                            verified=True,
                        ),
                        action=ActionType.DONE,
                        window_title=state.window_title,
                    )
                    break

                # ── PHASE 4: SAFETY CHECK (Human-in-the-Loop Gate) ───────────
                target_el = state.find_by_ref(chosen_action.target_ref)
                safety = self.safety_guard.evaluate(chosen_action, state, target_el)
                badge = action_badge_label(chosen_action.action)
                is_skill_step = chosen_action.source == "local_skill"

                # ── MODE B: COPILOT_AR (ZERO automatic clicks!) ──────────────
                if mode == AgentMode.COPILOT_AR:
                    variant: Literal["guide", "safety"] = "safety" if safety.is_paused else "guide"
                    guide_text = chosen_action.instruction or (
                        f"Interact with {chosen_action.target_label or chosen_action.action.value}"
                    )
                    if safety.is_paused:
                        guide_text = f"⚠ Sensitive: {guide_text}"

                    action_seq += 1
                    highlight = HighlightPayload(
                        visible=chosen_action.target_rect is not None,
                        rect=chosen_action.target_rect,
                        prev_rect=prev_action_rect,
                        label=chosen_action.target_label or chosen_action.action.value.upper(),
                        instruction=guide_text,
                        step_index=step,
                        total_steps=limit,
                        variant=variant,
                        target_ref=chosen_action.target_ref,
                        action=chosen_action.action,
                        action_badge=badge,
                        action_seq=action_seq,
                        is_skill_replay=is_skill_step,
                        window_title=state.window_title,
                    )
                    # Arm wait event BEFORE emitting GUIDING so synchronous/fast clients cannot race
                    self._copilot_signal = "next"
                    self._copilot_waiting = True
                    self._copilot_event.clear()

                    await emit_state(
                        AgentPhase.GUIDING,
                        guide_text,
                        step=step,
                        highlight=highlight,
                    )
                    guide_target = chosen_action.target_label or chosen_action.action.value
                    await emit_trace(
                        StepTraceEntry(
                            step=step,
                            phase=AgentPhase.GUIDING,
                            title=f"Guide: {guide_target}",
                            detail=guide_text,
                            source="safety" if safety.is_paused else "system",
                        ),
                        action=chosen_action.action,
                        target_label=guide_target,
                        target_rect=chosen_action.target_rect,
                        prev_rect=prev_action_rect,
                        window_title=state.window_title,
                    )

                    signal = await self._wait_for_copilot_advance()
                    if self._stop_event.is_set():
                        final_phase = AgentPhase.STOPPED
                        final_status = "Co-Pilot session stopped (Esc)."
                        break
                    if signal == "replan" or self._pending_replan is not None:
                        continue
                    if signal == "complete":
                        final_phase = AgentPhase.COMPLETED
                        final_status = "Co-Pilot guidance marked complete by user."
                        break

                    if chosen_action.target_rect is not None:
                        prev_action_rect = chosen_action.target_rect
                    history.append(
                        f"Guided({signal}): {chosen_action.action.value} "
                        f"{chosen_action.target_label}"
                    )
                    self._apply_mock_simulation(mock_sim_state, chosen_action)
                    continue

                # ── MODE A: AUTO_ACT SAFETY PAUSE HANDLER ────────────────────
                if safety.is_paused and safety.confirmation_id:
                    metrics.safety_pauses += 1
                    cmd_preview = self._build_command_preview(chosen_action)
                    safety_prompt = SafetyPromptPayload(
                        confirmation_id=safety.confirmation_id,
                        run_id=run_id,
                        step=step,
                        risk_level=safety.risk_level,
                        category=safety.category,
                        reason=safety.reason,
                        summary=safety.summary,
                        matched_rules=safety.matched_rules,
                        action=chosen_action.action,
                        target_label=chosen_action.target_label,
                        target_rect=chosen_action.target_rect,
                        window_title=state.window_title,
                        command_preview=cmd_preview,
                    )
                    action_seq += 1
                    safety_highlight = HighlightPayload(
                        visible=chosen_action.target_rect is not None,
                        rect=chosen_action.target_rect,
                        prev_rect=prev_action_rect,
                        label=f"SAFETY PAUSE · {safety.risk_level.value}",
                        instruction=safety.summary,
                        step_index=step,
                        total_steps=limit,
                        variant="safety",
                        target_ref=chosen_action.target_ref,
                        action=chosen_action.action,
                        action_badge=badge,
                        action_seq=action_seq,
                        is_skill_replay=is_skill_step,
                        window_title=state.window_title,
                    )
                    # Arm pending confirmation BEFORE emitting SAFETY_PAUSE to avoid response races
                    self._pending_confirmation_id = safety.confirmation_id
                    self._safety_decision = None
                    self._safety_event.clear()

                    confirm_target = chosen_action.target_label or chosen_action.action.value
                    await emit_state(
                        AgentPhase.SAFETY_PAUSE,
                        f"Confirmation required: {confirm_target}",
                        step=step,
                        highlight=safety_highlight,
                        safety_prompt=safety_prompt,
                    )
                    await emit_trace(
                        StepTraceEntry(
                            step=step,
                            phase=AgentPhase.SAFETY_PAUSE,
                            title=f"Safety Pause ({safety.risk_level.value})",
                            detail=safety.reason,
                            source="safety",
                        ),
                        action=chosen_action.action,
                        target_label=confirm_target,
                        target_rect=chosen_action.target_rect,
                        prev_rect=prev_action_rect,
                        window_title=state.window_title,
                    )

                    decision = await self._wait_for_safety_decision()
                    if self._stop_event.is_set():
                        final_phase = AgentPhase.STOPPED
                        final_status = "Halted during Safety Pause (Esc)."
                        break
                    if decision == "replan" or self._pending_replan is not None:
                        continue

                    if decision != "approve":
                        await emit_trace(
                            StepTraceEntry(
                                step=step,
                                phase=AgentPhase.SAFETY_PAUSE,
                                title="Action Rejected",
                                detail=f"User denied: {safety.summary}",
                                source="user",
                                verified=False,
                            ),
                            action=chosen_action.action,
                            target_label=confirm_target,
                            target_rect=chosen_action.target_rect,
                            window_title=state.window_title,
                        )
                        if self.stop_on_safety_reject:
                            final_phase = AgentPhase.STOPPED
                            final_status = "Action blocked by user at Safety Gate."
                            break
                        history.append(f"Rejected by user: {chosen_action.target_label}")
                        last_feedback = "Previous sensitive action was rejected by the user."
                        continue

                    # Issue single-use token so ActionExecutor allows approved raw shell calls
                    token = self.safety_guard.approvals.issue()
                    chosen_action = chosen_action.model_copy(
                        update={"safety_approval_token": token}
                    )
                    await emit_trace(
                        StepTraceEntry(
                            step=step,
                            phase=AgentPhase.SAFETY_PAUSE,
                            title="Action Approved",
                            detail=f"User approved: {safety.summary}",
                            source="user",
                        ),
                        action=chosen_action.action,
                        target_label=confirm_target,
                        target_rect=chosen_action.target_rect,
                        window_title=state.window_title,
                    )

                # ── PHASE 5: ACT (with Ghost Cursor vector & ripple telemetry) ─
                action_seq += 1
                act_highlight = HighlightPayload(
                    visible=chosen_action.target_rect is not None,
                    rect=chosen_action.target_rect,
                    prev_rect=prev_action_rect,
                    label=chosen_action.target_label or chosen_action.action.value.upper(),
                    instruction=chosen_action.instruction
                    or f"Executing {chosen_action.action.value}",
                    step_index=step,
                    total_steps=limit,
                    variant="active",
                    target_ref=chosen_action.target_ref,
                    action=chosen_action.action,
                    action_badge=badge,
                    action_seq=action_seq,
                    is_skill_replay=is_skill_step,
                    window_title=state.window_title,
                )
                await emit_state(
                    AgentPhase.ACTING,
                    chosen_action.instruction
                    or f"Executing {chosen_action.action.value} on {chosen_action.target_label}…",
                    step=step,
                    highlight=act_highlight,
                )

                exec_result = await asyncio.to_thread(self.executor.execute, chosen_action)
                if exec_result.success:
                    self._apply_mock_simulation(mock_sim_state, chosen_action)
                    if chosen_action.source != "local_popup":
                        recorded_skill_steps.append(
                            build_skill_step_from_action(
                                index=len(recorded_skill_steps) + 1,
                                action=chosen_action,
                                state=state,
                                point=exec_result.click_point,
                            )
                        )
                    if self.skill_recorder is not None and self.skill_recorder.is_recording:
                        self.skill_recorder.record_action(
                            chosen_action, state, point=exec_result.click_point
                        )

                if self.settings.step_delay_ms > 0 and not self._stop_event.is_set():
                    await self._interruptible_sleep(self.settings.step_delay_ms / 1000.0)

                if self._stop_event.is_set():
                    final_phase = AgentPhase.STOPPED
                    final_status = "Halted by Emergency Stop (Esc)."
                    break

                # ── PHASE 6: VERIFY & SELECTIVE RECOVERY ─────────────────────
                await emit_state(
                    AgentPhase.VERIFYING,
                    "Verifying screen diff…",
                    step=step,
                    highlight=act_highlight,
                )
                after_state = await self._observe_compact()
                verification = self.verifier.verify(
                    action=chosen_action,
                    execution=exec_result,
                    before=state,
                    after=after_state,
                    consecutive_failures=consecutive_failures,
                    recent_hashes=recent_hashes,
                    expected_window_hint=expected_window_hint,
                )

                soft_skill_ok = (
                    is_skill_step
                    and exec_result.success
                    and chosen_action.action
                    in {
                        ActionType.CLICK,
                        ActionType.DOUBLE_CLICK,
                        ActionType.RIGHT_CLICK,
                        ActionType.HOTKEY,
                        ActionType.SCROLL,
                        ActionType.WAIT,
                        ActionType.FOCUS_WINDOW,
                    }
                )

                if verification.verified or soft_skill_ok:
                    consecutive_failures = 0
                    executed_label = chosen_action.target_label or chosen_action.app_name or ""
                    history.append(f"Executed: {chosen_action.action.value}:{executed_label}")
                    if chosen_action.source == "local_popup":
                        metrics.popups_intercepted += 1
                    verified_hl = act_highlight.model_copy(update={"variant": "verified"})
                    await emit_state(
                        AgentPhase.VERIFYING,
                        f"Verified: {chosen_action.target_label or chosen_action.action.value}",
                        step=step,
                        highlight=verified_hl,
                    )
                    verify_source: Literal["local", "skill", "system"] = (
                        "skill"
                        if is_skill_step
                        else "local"
                        if chosen_action.source.startswith("local_")
                        else "system"
                    )
                    await emit_trace(
                        StepTraceEntry(
                            step=step,
                            phase=AgentPhase.VERIFYING,
                            title=f"Verified ({chosen_action.action.value})",
                            detail=(
                                verification.reason
                                if verification.verified
                                else "Skill step executed cleanly (screen diff optional)."
                            ),
                            source=verify_source,
                            verified=True,
                            duration_ms=exec_result.duration_ms,
                        ),
                        action=chosen_action.action,
                        target_label=executed_label,
                        target_rect=chosen_action.target_rect,
                        prev_rect=prev_action_rect,
                        window_title=after_state.window_title,
                    )
                    if chosen_action.target_rect is not None:
                        prev_action_rect = chosen_action.target_rect
                else:
                    consecutive_failures += 1
                    metrics.recoveries_triggered += 1
                    last_feedback = verification.reason
                    await emit_trace(
                        StepTraceEntry(
                            step=step,
                            phase=AgentPhase.VERIFYING,
                            title=f"Recovery: {verification.strategy.value}",
                            detail=verification.reason,
                            source="local",
                            verified=False,
                            duration_ms=exec_result.duration_ms,
                        ),
                        action=chosen_action.action,
                        target_label=chosen_action.target_label,
                        target_rect=chosen_action.target_rect,
                        prev_rect=prev_action_rect,
                        window_title=after_state.window_title,
                    )

                    if verification.strategy == RecoveryStrategy.ABORT_LOOP:
                        final_phase = AgentPhase.ERROR
                        final_status = f"Stopped to prevent retry loop: {verification.reason}"
                        break
                    if verification.strategy == RecoveryStrategy.ESCALATE_VISION:
                        force_vision_next = True
                    elif verification.recovery_action is not None:
                        pending_recovery_action = verification.recovery_action
            else:
                final_phase = AgentPhase.STOPPED
                final_status = f"Reached max step budget ({limit})."

        finally:
            self._active = False
            self._copilot_waiting = False
            self._pending_confirmation_id = None
            self._pending_replan = None
            await emit_state(
                final_phase,
                final_status,
                step=metrics.total_steps,
                active=False,
                highlight=HighlightPayload(visible=False),
                safety_prompt=None,
            )
            session_record = SessionRecord(
                run_id=run_id,
                prompt=prompt,
                mode=mode,
                final_phase=final_phase,
                status_text=final_status,
                started_at=started_at,
                ended_at=utc_now_iso(),
                duration_ms=round((time.perf_counter() - run_started_perf) * 1000.0, 1),
                steps_executed=metrics.total_steps,
                metrics=metrics.model_copy(),
                replan_prompts=list(replan_prompts),
                skill_slug=skill.slug if skill is not None else None,
                timeline=timeline,
                recorded_skill_steps=recorded_skill_steps,
            )
            if self.on_session_complete is not None:
                with contextlib.suppress(Exception):
                    await self.on_session_complete(session_record)

        return RunSummary(
            run_id=run_id,
            mode=mode,
            final_phase=final_phase,
            status_text=final_status,
            steps_executed=metrics.total_steps,
            metrics=metrics,
            trace=trace,
            highlights_emitted=highlights,
            replan_prompts=replan_prompts,
            skill_slug=skill.slug if skill is not None else None,
            recorded_skill_steps=recorded_skill_steps,
            session_record=session_record,
        )

    async def _observe_compact(self) -> CompactScreenState:
        snapshot = await asyncio.to_thread(self.observer.capture)
        return self.serializer.serialize(snapshot)

    async def _run_fast_local(
        self,
        *,
        prompt: str,
        state: CompactScreenState,
        mode: AgentMode,
        step: int,
        normalizer_attempted: bool,
        metrics: RuntimeMetrics,
    ) -> tuple[PlannedAction | None, dict[str, object]]:
        meta: dict[str, object] = {"normalizer_checked": False}

        # 1. Start-state normalizer (only at beginning of run)
        if self.settings.enable_start_state_normalizer and not normalizer_attempted and step == 1:
            meta["normalizer_checked"] = True
            norm = self.normalizer.normalize(prompt, state, already_attempted=False)
            if norm.target_app:
                meta["target_app_hint"] = norm.target_app
            if norm.action is not None:
                metrics.local_zero_token_actions += 1
                metrics.tokens_saved_estimate += norm.tokens_saved_estimate
                if mode == AgentMode.COPILOT_AR:
                    meta["title"] = f"Local Hint ({norm.status})"
                    meta["status_text"] = f"Open or switch to {norm.target_app} first."
                    return norm.action, meta
                meta["title"] = f"Start Normalizer ({norm.status})"
                meta["status_text"] = norm.reason
                meta["tokens_saved"] = norm.tokens_saved_estimate
                return norm.action, meta

        # 2. Zero-token non-sensitive pop-up interceptor
        if self.settings.enable_local_popup_interceptor:
            popup = self.popup_interceptor.inspect(state)
            if popup.intercepted and popup.action is not None:
                metrics.local_zero_token_actions += 1
                metrics.tokens_saved_estimate += popup.tokens_saved_estimate
                meta["title"] = f"Popup Intercept ({popup.category})"
                meta["status_text"] = popup.reason
                meta["tokens_saved"] = popup.tokens_saved_estimate
                return popup.action, meta

        return None, meta

    @staticmethod
    def _ground_action_rect(action: PlannedAction, state: CompactScreenState) -> PlannedAction:
        if action.target_rect is None and action.target_ref:
            el = state.find_by_ref(action.target_ref)
            if el is not None:
                return action.model_copy(
                    update={
                        "target_rect": el.rect,
                        "target_label": action.target_label or el.name or el.role,
                    }
                )
        return action

    async def _wait_for_safety_decision(self) -> Literal["approve", "reject", "replan"]:
        await self._safety_event.wait()
        self._pending_confirmation_id = None
        return self._safety_decision or "reject"

    async def _wait_for_copilot_advance(
        self,
    ) -> Literal["next", "skip", "complete", "replan"]:
        await self._copilot_event.wait()
        self._copilot_waiting = False
        return self._copilot_signal

    async def _interruptible_sleep(self, seconds: float) -> None:
        stop_wait = asyncio.create_task(self._stop_event.wait())
        replan_wait = asyncio.create_task(self._replan_event.wait())
        try:
            await asyncio.wait(
                {stop_wait, replan_wait},
                timeout=seconds,
                return_when=asyncio.FIRST_COMPLETED,
            )
        finally:
            for task in (stop_wait, replan_wait):
                if not task.done():
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task

    @staticmethod
    def _build_command_preview(action: PlannedAction) -> str:
        if action.action == ActionType.OPEN_APP and action.app_name:
            return " ".join([action.app_name, *action.app_args]).strip()[:240]
        if action.action == ActionType.TYPE and action.text:
            return action.text[:240]
        if action.action == ActionType.HOTKEY and action.keys:
            return "+".join(k.upper() for k in action.keys)
        return f"{action.action.value} → {action.target_label or action.target_ref or 'target'}"

    def _init_mock_simulation(self, prompt: str) -> dict[str, object] | None:
        if not self.enable_mock_state_sim or not isinstance(self.observer, MockObserver):
            return None
        if self.observer._factory is not None or len(self.observer._snapshots) > 1:
            return None
        p_lower = prompt.lower()
        include_popup = "pop" in p_lower or "release notes" in p_lower
        include_delete = any(kw in p_lower for kw in ("delete", "hapus", "remove"))
        state_bag: dict[str, object] = {
            "popup": include_popup,
            "delete_btn": include_delete,
            "text": "",
            "saved": False,
            "title": "Untitled - Notepad",
        }
        self.observer.reset(
            [
                build_demo_desktop_snapshot(
                    window_title=str(state_bag["title"]),
                    editor_text="",
                    include_update_popup=include_popup,
                    include_delete_button=include_delete,
                )
            ]
        )
        return state_bag

    def _apply_mock_simulation(self, bag: dict[str, object] | None, action: PlannedAction) -> None:
        if bag is None or not isinstance(self.observer, MockObserver):
            return
        if action.source == "local_popup":
            bag["popup"] = False
        elif action.action == ActionType.TYPE and action.text:
            bag["text"] = action.text
            bag["title"] = "*Untitled - Notepad"
        elif action.action == ActionType.CLICK and "save" in action.target_label.lower():
            bag["saved"] = True
            bag["title"] = "release-notes.txt - Notepad"
        elif action.action == ActionType.CLICK and "delete" in action.target_label.lower():
            bag["delete_btn"] = False
            bag["text"] = ""
            bag["title"] = "Empty Workspace - Notepad"
        elif action.action == ActionType.OPEN_APP:
            bag["title"] = f"{action.target_label or action.app_name} (Executed)"

        self.observer.reset(
            [
                build_demo_desktop_snapshot(
                    window_title=str(bag["title"]),
                    editor_text=str(bag["text"]),
                    include_update_popup=bool(bag["popup"]),
                    include_delete_button=bool(bag["delete_btn"]),
                )
            ]
        )
