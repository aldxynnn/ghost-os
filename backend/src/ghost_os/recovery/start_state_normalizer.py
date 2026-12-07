"""Zero-token start-state normalizer: focuses or opens the target Windows app locally."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ghost_os.schemas import ActionType, CompactScreenState, PlannedAction


@dataclass(frozen=True)
class AppSignature:
    """Canonical definition of a recognized Windows application."""

    canonical_name: str
    executable: str
    prompt_aliases: tuple[str, ...]
    process_names: tuple[str, ...]
    title_keywords: tuple[str, ...]


DEFAULT_APP_CATALOG: tuple[AppSignature, ...] = (
    AppSignature(
        canonical_name="Notepad",
        executable="notepad.exe",
        prompt_aliases=("notepad", "catatan"),
        process_names=("notepad.exe",),
        title_keywords=("notepad",),
    ),
    AppSignature(
        canonical_name="Calculator",
        executable="calc.exe",
        prompt_aliases=("calculator", "kalkulator", "calc"),
        process_names=("calculatorapp.exe", "calculator.exe", "calc.exe"),
        title_keywords=("calculator", "kalkulator"),
    ),
    AppSignature(
        canonical_name="File Explorer",
        executable="explorer.exe",
        prompt_aliases=("file explorer", "windows explorer", "explorer"),
        process_names=("explorer.exe",),
        title_keywords=("file explorer", "this pc", "documents", "downloads"),
    ),
    AppSignature(
        canonical_name="Microsoft Edge",
        executable="msedge.exe",
        prompt_aliases=("microsoft edge", "edge"),
        process_names=("msedge.exe",),
        title_keywords=("microsoft edge", "edge"),
    ),
    AppSignature(
        canonical_name="Google Chrome",
        executable="chrome.exe",
        prompt_aliases=("google chrome", "chrome"),
        process_names=("chrome.exe",),
        title_keywords=("google chrome", "chrome"),
    ),
    AppSignature(
        canonical_name="Visual Studio Code",
        executable="code",
        prompt_aliases=("visual studio code", "vs code", "vscode"),
        process_names=("code.exe",),
        title_keywords=("visual studio code",),
    ),
    AppSignature(
        canonical_name="Settings",
        executable="ms-settings:",
        prompt_aliases=("windows settings", "settings", "pengaturan"),
        process_names=("systemsettings.exe",),
        title_keywords=("settings", "pengaturan"),
    ),
    AppSignature(
        canonical_name="Paint",
        executable="mspaint.exe",
        prompt_aliases=("mspaint", "paint"),
        process_names=("mspaint.exe",),
        title_keywords=("paint",),
    ),
    AppSignature(
        canonical_name="Task Manager",
        executable="taskmgr.exe",
        prompt_aliases=("task manager", "taskmgr"),
        process_names=("taskmgr.exe",),
        title_keywords=("task manager",),
    ),
    AppSignature(
        canonical_name="Windows Terminal",
        executable="wt.exe",
        prompt_aliases=("windows terminal", "terminal"),
        process_names=("windowsterminal.exe", "wt.exe"),
        title_keywords=("windows terminal", "powershell", "command prompt"),
    ),
)


@dataclass(frozen=True)
class NormalizationResult:
    """Outcome of local start-state analysis (0 LLM tokens consumed)."""

    status: str  # "no_target" | "already_focused" | "focus_window" | "open_app"
    target_app: str | None = None
    action: PlannedAction | None = None
    reason: str = ""
    tokens_saved_estimate: int = 0


class StartStateNormalizer:
    """Detects intended target application from user prompt and normalizes focus locally."""

    def __init__(self, catalog: tuple[AppSignature, ...] = DEFAULT_APP_CATALOG) -> None:
        self.catalog = catalog
        # Precompile longest-alias-first word-boundary patterns for deterministic matching
        pairs: list[tuple[re.Pattern[str], AppSignature]] = []
        for app in catalog:
            for alias in app.prompt_aliases:
                pairs.append((re.compile(rf"\b{re.escape(alias)}\b", re.IGNORECASE), app))
        self._patterns = sorted(pairs, key=lambda p: len(p[0].pattern), reverse=True)

    def detect_target_apps(self, prompt: str) -> list[AppSignature]:
        """Return all matching known Windows applications (deduplicated, longest alias first)."""
        matches: list[AppSignature] = []
        seen: set[str] = set()
        for pattern, signature in self._patterns:
            if signature.canonical_name not in seen and pattern.search(prompt):
                seen.add(signature.canonical_name)
                matches.append(signature)
        return matches

    def detect_target_app(self, prompt: str) -> AppSignature | None:
        """Identify the primary matching known Windows application in a task prompt."""
        matches = self.detect_target_apps(prompt)
        return matches[0] if matches else None

    @staticmethod
    def _is_foreground(app: AppSignature, state: CompactScreenState) -> bool:
        proc_lower = state.process_name.strip().lower()
        title_lower = state.window_title.strip().lower()
        return proc_lower in app.process_names or any(
            kw in title_lower for kw in app.title_keywords
        )

    def normalize(
        self, prompt: str, state: CompactScreenState, *, already_attempted: bool = False
    ) -> NormalizationResult:
        """Return a zero-token FOCUS_WINDOW or OPEN_APP action if target app is not active."""
        if already_attempted:
            return NormalizationResult(
                status="no_target",
                reason="Start state normalization already attempted for this run.",
            )

        candidates = self.detect_target_apps(prompt)
        if not candidates:
            return NormalizationResult(
                status="no_target",
                reason="No explicit target application alias detected in prompt.",
            )

        # If a mentioned app is already active (e.g. "open Settings in Notepad"), stay in it
        for candidate in candidates:
            if self._is_foreground(candidate, state):
                return NormalizationResult(
                    status="already_focused",
                    target_app=candidate.canonical_name,
                    reason=f"{candidate.canonical_name} is already in the foreground.",
                )

        # Avoid launching Windows Settings when the active app exposes its own Settings button
        prompt_lower = prompt.lower()
        non_settings = [c for c in candidates if c.canonical_name != "Settings"]
        target = (
            non_settings[0]
            if non_settings and "windows settings" not in prompt_lower
            else candidates[0]
        )
        if (
            target.canonical_name == "Settings"
            and "windows settings" not in prompt_lower
            and any(el.name.strip().lower() in {"settings", "pengaturan"} for el in state.elements)
        ):
            return NormalizationResult(
                status="no_target",
                reason="Active window already contains an in-app Settings control.",
            )

        # Prefer focusing an existing open window over launching a duplicate instance
        for win_title in state.open_windows:
            w_lower = win_title.lower()
            if any(kw in w_lower for kw in target.title_keywords):
                action = PlannedAction(
                    action=ActionType.FOCUS_WINDOW,
                    window_title=win_title,
                    target_label=target.canonical_name,
                    instruction=f"Focus {target.canonical_name} window locally",
                    thought=f"Zero-token normalizer matched open window '{win_title}'.",
                    source="local_normalizer",
                    confidence=0.98,
                )
                return NormalizationResult(
                    status="focus_window",
                    target_app=target.canonical_name,
                    action=action,
                    reason=f"Bringing open '{win_title}' window to foreground locally (0 tokens).",
                    tokens_saved_estimate=420,
                )

        action = PlannedAction(
            action=ActionType.OPEN_APP,
            app_name=target.executable,
            target_label=target.canonical_name,
            instruction=f"Launch {target.canonical_name} locally",
            thought=f"Zero-token normalizer launching '{target.executable}'.",
            source="local_normalizer",
            confidence=0.95,
        )
        return NormalizationResult(
            status="open_app",
            target_app=target.canonical_name,
            action=action,
            reason=f"Opening {target.canonical_name} ({target.executable}) locally (0 tokens).",
            tokens_saved_estimate=450,
        )
