"""Offline zero-quota deterministic planner for testing and stable end-to-end demos."""

from __future__ import annotations

import asyncio
import re
import time

from ghost_os.planner.base import PlanRequest, PlanResult
from ghost_os.schemas import ActionType, AgentMode, CompactElement, PlannedAction, Rect

_SAFETY_PROMPT_RE = re.compile(
    r"\b(delete|hapus|remove|format|pay|bayar|transfer|checkout|send|kirim|password|otp|pin|rm\s+-rf|terminal|shutdown)\b",
    re.IGNORECASE,
)

DEMO_SCENARIOS: list[dict[str, str]] = [
    {
        "id": "notepad_draft",
        "title": "Draft Release Notes",
        "prompt": "Open Notepad, dismiss pop-up, write GhostOS v2.0 release notes, and save draft",
        "mode": "AUTO_ACT",
        "tag": "Zero-Token + Auto",
    },
    {
        "id": "copilot_guide",
        "title": "Guide Settings & Draft",
        "prompt": "Guide me step-by-step to edit my draft and open Settings in Notepad",
        "mode": "COPILOT_AR",
        "tag": "Co-Pilot AR",
    },
    {
        "id": "safety_delete",
        "title": "Test Safety Gate (Delete)",
        "prompt": "Delete permanently all old drafts in Notepad",
        "mode": "AUTO_ACT",
        "tag": "Safety Pause",
    },
    {
        "id": "safety_terminal",
        "title": "Test Safety Gate (Shell)",
        "prompt": "Run terminal command rm -rf C:\\temp\\cache",
        "mode": "AUTO_ACT",
        "tag": "Shell Guard",
    },
]


class MockPlanner:
    """Deterministic offline planner that requires zero API keys and zero quota."""

    def __init__(self, *, simulated_latency_ms: int = 0) -> None:
        self.simulated_latency_ms = simulated_latency_ms
        self.call_count = 0

    async def plan(self, request: PlanRequest) -> PlanResult:
        started = time.perf_counter()
        self.call_count += 1
        if self.simulated_latency_ms > 0:
            await asyncio.sleep(self.simulated_latency_ms / 1000.0)

        action = self._select_action(request)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return PlanResult(
            action=action,
            tokens_used=0,
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=latency_ms,
            model="ghost-mock-v1",
            used_vision=request.vision_frame is not None,
        )

    def _select_action(self, request: PlanRequest) -> PlannedAction:
        prompt_lower = request.prompt.lower()
        els = request.state.elements

        # 1. Dangerous terminal command scenario -> tests SafetyGuard shell rules
        if (
            "rm -rf" in prompt_lower
            or "format c:" in prompt_lower
            or "powershell -enc" in prompt_lower
        ):
            if request.step == 1 or not any("Executed:" in h for h in request.history):
                cmd = "format c: /q" if "format c:" in prompt_lower else "rm -rf ./temp_cache"
                return PlannedAction(
                    action=ActionType.OPEN_APP,
                    app_name="powershell.exe",
                    app_args=["-Command", cmd],
                    target_label=f"powershell.exe -Command {cmd}",
                    target_rect=self._first_rect_or_default(els),
                    instruction=f"Execute shell command: {cmd}",
                    thought="MockPlanner simulating shell execution to verify SafetyGuard pause.",
                    source="mock",
                    confidence=0.99,
                )
            return PlannedAction(
                action=ActionType.DONE,
                instruction="Approved command flow completed.",
                thought="Destructive demo finished after explicit approval.",
                source="mock",
                confidence=1.0,
            )

        # 2. Destructive / sensitive UI click scenario -> tests SafetyGuard UI rules
        is_mesh_record_prompt = (
            "android mesh" in prompt_lower or "top pick:" in prompt_lower
        ) and any(kw in prompt_lower for kw in ("notepad", "record", "catat", "write", "tulis"))
        if not is_mesh_record_prompt and _SAFETY_PROMPT_RE.search(request.prompt):
            already_triggered = any(
                "delete permanently" in h.lower() or "checkout" in h.lower() or "send" in h.lower()
                for h in request.history
            )
            if already_triggered:
                return PlannedAction(
                    action=ActionType.DONE,
                    instruction="Sensitive action completed after explicit user confirmation.",
                    thought="Safety-gated step already executed and verified.",
                    source="mock",
                    confidence=1.0,
                )

            delete_el = self._find_matching(
                els,
                ("delete", "hapus", "remove", "pay", "checkout", "transfer", "send", "password"),
            )
            if delete_el is not None:
                return PlannedAction(
                    action=ActionType.CLICK,
                    target_ref=delete_el.ref,
                    target_rect=delete_el.rect,
                    target_label=delete_el.name,
                    instruction=f"Click '{delete_el.name}' (requires confirmation)",
                    thought=f"Targeting '{delete_el.name}' so SafetyGate prompts human review.",
                    source="mock",
                    confidence=0.95,
                )

            # Synthetic target label when running on an arbitrary live screen
            return PlannedAction(
                action=ActionType.CLICK,
                target_rect=Rect(left=780, top=700, right=944, bottom=734),
                target_label="Delete Permanently",
                instruction="Click 'Delete Permanently' to remove drafts",
                thought="Simulating destructive button target for offline Safety Gate demo.",
                source="mock",
                confidence=0.95,
            )

        # 3. Co-Pilot AR visual guidance sequence (never auto-clicks)
        if request.mode == AgentMode.COPILOT_AR:
            return self._select_copilot_step(request)

        # 4. Notepad / Draft writing multi-step Auto-Act scenario
        editor = self._find_by_role_or_name(els, roles=("edit", "doc"), hints=("editor", "text"))
        save_btn = self._find_matching(els, ("save draft", "save", "simpan"))
        typed_done = any("type:" in h.lower() or "typed" in h.lower() for h in request.history)
        saved_done = any("save draft" in h.lower() for h in request.history)

        if editor is not None and not typed_done and not editor.val.strip():
            sample_text = "GhostOS v2.0 — Autonomous Windows Operator & Visual Co-Pilot ready."
            if "android mesh" in prompt_lower or "top pick:" in prompt_lower:
                sample_text = request.prompt.strip()[:360]
            return PlannedAction(
                action=ActionType.TYPE,
                target_ref=editor.ref,
                target_rect=editor.rect,
                target_label=editor.name or "Text Editor",
                text=sample_text,
                instruction=(
                    "Type Android Mesh findings into Text Editor"
                    if "android mesh" in prompt_lower or "top pick:" in prompt_lower
                    else "Type release notes into Text Editor"
                ),
                thought="Editor is empty; inserting requested draft text.",
                source="mock",
                confidence=0.96,
            )

        if save_btn is not None and not saved_done:
            return PlannedAction(
                action=ActionType.CLICK,
                target_ref=save_btn.ref,
                target_rect=save_btn.rect,
                target_label=save_btn.name,
                instruction=f"Click '{save_btn.name}' to store the draft",
                thought="Draft text present; saving draft.",
                source="mock",
                confidence=0.97,
            )

        if typed_done and saved_done:
            return PlannedAction(
                action=ActionType.DONE,
                instruction="Release notes written and saved cleanly (0 API tokens used).",
                thought="All workflow goals verified.",
                source="mock",
                confidence=1.0,
            )

        # 5. Generic live-screen single/two-step deterministic fallback
        if request.step >= 3 or len(request.history) >= 2:
            return PlannedAction(
                action=ActionType.DONE,
                instruction="Mock workflow finished cleanly (0 API tokens used).",
                thought="Reached terminal step of offline mock workflow.",
                source="mock",
                confidence=1.0,
            )

        interactive = [
            el for el in els if el.enabled and el.role in {"btn", "edit", "menu", "tab", "link"}
        ]
        if interactive:
            pick = interactive[min(len(request.history), len(interactive) - 1)]
            return PlannedAction(
                action=ActionType.CLICK,
                target_ref=pick.ref,
                target_rect=pick.rect,
                target_label=pick.name or pick.role,
                instruction=f"Interact with '{pick.name or pick.ref}'",
                thought=f"MockPlanner selecting visible control {pick.ref}.",
                source="mock",
                confidence=0.88,
            )

        return PlannedAction(
            action=ActionType.DONE,
            instruction="No further interactive targets detected.",
            thought="Mock screen complete.",
            source="mock",
            confidence=0.9,
        )

    def _select_copilot_step(self, request: PlanRequest) -> PlannedAction:
        els = request.state.elements
        guided_count = len(request.history)
        preferred: list[tuple[CompactElement, str]] = []

        editor = self._find_by_role_or_name(els, roles=("edit", "doc"), hints=("editor", "text"))
        if editor is not None:
            preferred.append((editor, "Klik area Text Editor lalu ketik draf catatan Anda."))

        save_btn = self._find_matching(els, ("save draft", "save"))
        if save_btn is not None:
            preferred.append((save_btn, "Klik 'Save Draft' untuk menyimpan perubahan dengan aman."))

        settings_btn = self._find_matching(els, ("settings", "pengaturan", "file"))
        if settings_btn is not None:
            preferred.append(
                (settings_btn, f"Buka '{settings_btn.name}' untuk menyesuaikan preferensi.")
            )

        if not preferred:
            for el in els:
                if el.enabled and el.role in {"btn", "edit", "link", "menu", "tab"} and el.name:
                    preferred.append((el, f"Arahkan dan klik '{el.name}' untuk melanjutkan."))
                if len(preferred) >= 3:
                    break

        if guided_count >= len(preferred):
            return PlannedAction(
                action=ActionType.DONE,
                instruction="Semua langkah panduan Co-Pilot AR telah selesai.",
                thought="All guided highlights acknowledged by user.",
                source="mock",
                confidence=1.0,
            )

        target_el, guidance = preferred[guided_count]
        return PlannedAction(
            action=ActionType.CLICK,
            target_ref=target_el.ref,
            target_rect=target_el.rect,
            target_label=target_el.name or target_el.ref,
            instruction=guidance,
            thought=f"Co-Pilot AR guiding step {guided_count + 1}/{len(preferred)}.",
            source="mock",
            confidence=0.96,
        )

    @staticmethod
    def _find_matching(
        elements: list[CompactElement], keywords: tuple[str, ...]
    ) -> CompactElement | None:
        for kw in keywords:
            for el in elements:
                if el.enabled and kw in el.name.lower():
                    return el
        return None

    @staticmethod
    def _find_by_role_or_name(
        elements: list[CompactElement],
        *,
        roles: tuple[str, ...],
        hints: tuple[str, ...],
    ) -> CompactElement | None:
        for el in elements:
            if el.enabled and el.role in roles:
                return el
        return MockPlanner._find_matching(elements, hints)

    @staticmethod
    def _first_rect_or_default(elements: list[CompactElement]) -> Rect:
        if elements:
            return elements[0].rect
        return Rect(left=260, top=180, right=820, bottom=520)
