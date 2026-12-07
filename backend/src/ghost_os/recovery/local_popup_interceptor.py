"""Zero-token local pop-up/dialog interceptor that ONLY closes non-sensitive clutter."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ghost_os.schemas import (
    ActionType,
    CompactElement,
    CompactScreenState,
    PlannedAction,
)

# Strict veto: NEVER auto-dismiss dialogs containing sensitive, destructive, auth, or error text.
_SENSITIVE_DIALOG_RE = re.compile(
    r"\b("
    r"delete|hapus|remove|uninstall|format|wipe|erase|overwrite|timpa|"
    r"save\s+changes|do\s+you\s+want\s+to\s+save|unsaved|simpan\s+perubahan|"
    r"password|kata\s+sandi|passcode|otp|pin|2fa|mfa|sign\s+in|log\s+in|login|authenticate|"
    r"pay|bayar|payment|checkout|transfer|purchase|beli|billing|credit\s+card|subscription\s+charge|"
    r"user\s+account\s+control|uac|administrator|elevat|security\s+warning|smartscreen|"
    r"certificate|firewall|allow\s+this\s+app|permission|access\s+denied|grant\s+access|"
    r"fatal\s+error|crash|corrupt|data\s+loss|reset|factory|restart\s+now|shutdown|format\s+disk"
    r")\b",
    re.IGNORECASE,
)

# Whitelisted benign dialog categories eligible for zero-token dismissal.
_BENIGN_POPUP_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "update_reminder",
        re.compile(
            r"\b(update\s+available|new\s+version|software\s+update|what'?s\s+new|release\s+notes|pembaruan\s+tersedia)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "cookie_banner",
        re.compile(
            r"\b(cookies?|we\s+value\s+your\s+privacy|privacy\s+preference|consent|manage\s+cookies)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "onboarding_tip",
        re.compile(
            r"\b(quick\s+tip|pro\s+tip|did\s+you\s+know|welcome\s+tour|get\s+started|feature\s+highlight|introducing)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "feedback_survey",
        re.compile(
            r"\b(rate\s+this\s+app|enjoying\s+|feedback|take\s+a\s+survey|how\s+likely\s+are\s+you|review\s+us)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "promo_or_newsletter",
        re.compile(
            r"\b(newsletter|subscribe\s+for\s+updates|turn\s+on\s+notifications|enable\s+notifications|default\s+browser|set\s+as\s+default|free\s+trial)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "telemetry_notice",
        re.compile(
            r"\b(diagnostic\s+data|usage\s+statistics|telemetry|help\s+improve)\b",
            re.IGNORECASE,
        ),
    ),
)

# Priority-ordered non-committal dismissal button labels (safest first).
_DISMISS_BUTTON_PRIORITY: tuple[re.Pattern[str], ...] = (
    re.compile(r"^remind\s+me\s+later$|^ingatkan\s+nanti$", re.IGNORECASE),
    re.compile(r"^not\s+now$|^maybe\s+later$|^ask\s+me\s+later$|^later$|^nanti$", re.IGNORECASE),
    re.compile(r"^no,?\s+thanks?$|^tidak,?\s+terima\s+kasih$", re.IGNORECASE),
    re.compile(
        r"^(?:reject\s+(?:all|non-essential)|essential\s+only|necessary\s+only|decline|tolak)$",
        re.IGNORECASE,
    ),
    re.compile(r"^skip(?:\s+for\s+now|\s+tour)?$|^lewati$", re.IGNORECASE),
    re.compile(r"^dismiss$|^abaikan$|^don'?t\s+show\s+again$", re.IGNORECASE),
    re.compile(r"^got\s+it$|^mengerti$", re.IGNORECASE),
    re.compile(r"^close(?:\s+dialog|\s+popup)?$|^tutup$|^[×✕x]$", re.IGNORECASE),
    re.compile(r"^cancel$|^batal$", re.IGNORECASE),
    re.compile(r"^ok$", re.IGNORECASE),
)

_CLICKABLE_DISMISS_ROLES: frozenset[str] = frozenset({"btn", "link", "menu"})


@dataclass(frozen=True)
class PopupInterceptionResult:
    """Result of inspecting the current CompactScreenState for dismissible pop-ups."""

    intercepted: bool
    category: str = ""
    action: PlannedAction | None = None
    reason: str = ""
    veto_reason: str = ""
    tokens_saved_estimate: int = 0


class LocalPopupInterceptor:
    """Detects and dismisses common non-sensitive pop-ups/dialogs locally (0 LLM tokens)."""

    def inspect(self, state: CompactScreenState) -> PopupInterceptionResult:
        """Inspect active UIA tree and return a local click action if safe to dismiss."""
        dialog_elements = [el for el in state.elements if el.in_dialog or el.role == "dlg"]

        if dialog_elements:
            return self._evaluate_candidate_group(
                dialog_elements,
                source_label="modal_dialog",
            )

        # Fallback: detect inline cookie/notification banners without formal #32770 flag
        banner_result = self._inspect_inline_banner(state.elements)
        if banner_result is not None:
            return banner_result

        return PopupInterceptionResult(intercepted=False, reason="No pop-up detected.")

    def _evaluate_candidate_group(
        self,
        elements: list[CompactElement],
        *,
        source_label: str,
    ) -> PopupInterceptionResult:
        if any(el.password for el in elements):
            return PopupInterceptionResult(
                intercepted=False,
                veto_reason="password_control_present",
                reason="Vetoed auto-dismiss: dialog contains a password input.",
            )

        corpus = " ".join(part for el in elements for part in (el.name, el.val) if part).strip()
        if not corpus:
            return PopupInterceptionResult(
                intercepted=False, reason="Dialog contains no readable text."
            )

        sensitive_match = _SENSITIVE_DIALOG_RE.search(corpus)
        if sensitive_match:
            return PopupInterceptionResult(
                intercepted=False,
                veto_reason=f"sensitive_keyword:{sensitive_match.group(0).lower()}",
                reason=(
                    f"Vetoed auto-dismiss: dialog matched sensitive term "
                    f"'{sensitive_match.group(0)}'."
                ),
            )

        matched_category = ""
        for category, pattern in _BENIGN_POPUP_PATTERNS:
            if pattern.search(corpus):
                matched_category = category
                break

        if not matched_category:
            return PopupInterceptionResult(
                intercepted=False,
                reason="Dialog did not match any whitelisted benign pop-up category.",
            )

        dismiss_btn = self._pick_dismiss_button(elements)
        if dismiss_btn is None:
            return PopupInterceptionResult(
                intercepted=False,
                category=matched_category,
                reason=(
                    f"Detected benign {matched_category} ({source_label}) "
                    "but found no safe dismiss button."
                ),
            )

        action = PlannedAction(
            action=ActionType.CLICK,
            target_ref=dismiss_btn.ref,
            target_rect=dismiss_btn.rect,
            target_label=dismiss_btn.name or "Dismiss Pop-up",
            instruction=f"Dismiss {matched_category.replace('_', ' ')} ({dismiss_btn.name})",
            thought=(
                f"Zero-token interceptor safely dismissing benign {matched_category} "
                f"via '{dismiss_btn.name}' ({dismiss_btn.ref})."
            ),
            source="local_popup",
            confidence=0.96,
        )
        return PopupInterceptionResult(
            intercepted=True,
            category=matched_category,
            action=action,
            reason=(
                f"Auto-dismissing non-sensitive {matched_category} "
                f"via '{dismiss_btn.name}' (0 tokens)."
            ),
            tokens_saved_estimate=520,
        )

    def _inspect_inline_banner(
        self, elements: list[CompactElement]
    ) -> PopupInterceptionResult | None:
        """Detect cookie/notification banners rendered inside standard browser panes."""
        cookie_or_notice = [
            el
            for el in elements
            if el.role == "txt"
            and any(
                pat.search(el.name)
                for cat, pat in _BENIGN_POPUP_PATTERNS
                if cat in {"cookie_banner", "promo_or_newsletter"}
            )
        ]
        if not cookie_or_notice:
            return None

        anchor = cookie_or_notice[0]
        # Gather sibling/nearby controls within 180px vertical band of the banner text
        band = [el for el in elements if abs(el.rect.center[1] - anchor.rect.center[1]) <= 180]
        if len(band) < 2:
            return None

        result = self._evaluate_candidate_group(band, source_label="inline_banner")
        return result if (result.intercepted or result.veto_reason) else None

    @staticmethod
    def _pick_dismiss_button(elements: list[CompactElement]) -> CompactElement | None:
        candidates = [
            el
            for el in elements
            if el.enabled and el.role in _CLICKABLE_DISMISS_ROLES and el.name.strip()
        ]
        for pattern in _DISMISS_BUTTON_PRIORITY:
            for el in candidates:
                label = el.name.strip()
                if pattern.match(label):
                    return el
        return None
