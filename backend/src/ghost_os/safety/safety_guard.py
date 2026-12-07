"""Human-in-the-Loop SafetyGuard that pauses destructive, sensitive, or raw shell actions."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass

from ghost_os.schemas import (
    ActionType,
    CompactElement,
    CompactScreenState,
    PlannedAction,
    RiskLevel,
    SafetyDecision,
    SafetyStatus,
    new_id,
)

TERMINAL_PROCESS_HINTS: frozenset[str] = frozenset(
    {
        "cmd.exe",
        "powershell.exe",
        "pwsh.exe",
        "windowsterminal.exe",
        "wt.exe",
        "bash.exe",
        "wsl.exe",
        "mintty.exe",
        "conhost.exe",
        "alacritty.exe",
        "wezterm-gui.exe",
        "hyper.exe",
    }
)

TERMINAL_TITLE_HINTS: tuple[str, ...] = (
    "command prompt",
    "windows powershell",
    "powershell",
    "windows terminal",
    "administrator: ",
    "bash",
    "ubuntu",
    "wsl",
    "git bash",
    "cmd.exe",
)

SHELL_APP_NAMES: frozenset[str] = frozenset(
    {
        "cmd",
        "cmd.exe",
        "powershell",
        "powershell.exe",
        "pwsh",
        "pwsh.exe",
        "bash",
        "bash.exe",
        "sh",
        "wsl",
        "wsl.exe",
        "cscript",
        "cscript.exe",
        "wscript",
        "wscript.exe",
        "mshta",
        "mshta.exe",
        "regedit",
        "regedit.exe",
        "diskpart",
        "diskpart.exe",
    }
)

MESSAGING_WINDOW_HINTS: tuple[str, ...] = (
    "mail",
    "outlook",
    "gmail",
    "thunderbird",
    "slack",
    "discord",
    "teams",
    "whatsapp",
    "telegram",
    "messages",
)

_RISK_ORDER: dict[RiskLevel, int] = {
    RiskLevel.SAFE: 0,
    RiskLevel.LOW: 1,
    RiskLevel.MEDIUM: 2,
    RiskLevel.HIGH: 3,
    RiskLevel.CRITICAL: 4,
}


@dataclass(frozen=True)
class _Rule:
    rule_id: str
    category: str
    risk: RiskLevel
    pattern: re.Pattern[str]
    message: str


_DESTRUCTIVE_RULES: tuple[_Rule, ...] = (
    _Rule(
        "destructive_delete",
        "destructive_action",
        RiskLevel.HIGH,
        re.compile(
            r"\b(delete|deleted|deleting|hapus|menghapus|permanently\s+delete|empty\s+recycle\s+bin)\b",
            re.IGNORECASE,
        ),
        "Action targets permanent or data-loss deletion.",
    ),
    _Rule(
        "destructive_remove",
        "destructive_action",
        RiskLevel.HIGH,
        re.compile(
            r"\b(remove|removing|uninstall|copot|purge|wipe|erase|shred|destroy)\b", re.IGNORECASE
        ),
        "Action removes or uninstalls files, items, or applications.",
    ),
    _Rule(
        "destructive_format",
        "destructive_action",
        RiskLevel.CRITICAL,
        re.compile(
            r"\b(format|reformat|factory\s+reset|reset\s+this\s+pc|clear\s+all\s+data)\b",
            re.IGNORECASE,
        ),
        "Action invokes formatting or full reset operation.",
    ),
)

_FINANCIAL_RULES: tuple[_Rule, ...] = (
    _Rule(
        "financial_pay",
        "financial_transaction",
        RiskLevel.CRITICAL,
        re.compile(
            r"\b(pay|pay\s+now|bayar|payment|pembayaran|charge\s+card|authorize\s+payment)\b",
            re.IGNORECASE,
        ),
        "Action initiates a monetary payment.",
    ),
    _Rule(
        "financial_transfer",
        "financial_transaction",
        RiskLevel.CRITICAL,
        re.compile(
            r"\b(transfer|wire\s+funds|send\s+money|kirim\s+uang|withdraw|tarik\s+dana|payout)\b",
            re.IGNORECASE,
        ),
        "Action transfers or withdraws funds.",
    ),
    _Rule(
        "financial_checkout",
        "financial_transaction",
        RiskLevel.CRITICAL,
        re.compile(
            r"\b(checkout|check\s+out|submit\s+order|place\s+order|confirm\s+order|buy\s+now|beli\s+sekarang|complete\s+purchase)\b",
            re.IGNORECASE,
        ),
        "Action completes checkout or submits a purchase order.",
    ),
)

_IRREVERSIBLE_SEND_RULES: tuple[_Rule, ...] = (
    _Rule(
        "outbound_send",
        "external_communication",
        RiskLevel.HIGH,
        re.compile(
            r"\b(send|resend|kirim|send\s+email|send\s+message|reply\s+all|broadcast|publish\s+now|submit\s+form)\b",
            re.IGNORECASE,
        ),
        "Action sends or publishes data externally.",
    ),
)

_CREDENTIAL_RULES: tuple[_Rule, ...] = (
    _Rule(
        "credential_password",
        "credential_or_secret",
        RiskLevel.CRITICAL,
        re.compile(r"\b(password|passwd|kata\s+sandi|passphrase|passcode)\b", re.IGNORECASE),
        "Action touches a password or passphrase field.",
    ),
    _Rule(
        "credential_otp_pin",
        "credential_or_secret",
        RiskLevel.CRITICAL,
        re.compile(
            r"\b(otp|one[\s-]time\s+(?:password|code)|verification\s+code|kode\s+verifikasi|2fa|mfa|pin|cvv|cvc|security\s+code)\b",
            re.IGNORECASE,
        ),
        "Action involves an OTP, 2FA code, PIN, or card security code.",
    ),
    _Rule(
        "credential_secret_key",
        "credential_or_secret",
        RiskLevel.CRITICAL,
        re.compile(
            r"\b(api[\s_-]?key|secret[\s_-]?key|private[\s_-]?key|seed\s+phrase|recovery\s+phrase|credit\s+card|kartu\s+kredit)\b",
            re.IGNORECASE,
        ),
        "Action handles an API key, private key, seed phrase, or payment card.",
    ),
)

_DANGEROUS_TERMINAL_RULES: tuple[_Rule, ...] = (
    _Rule(
        "terminal_rm_rf",
        "dangerous_terminal_command",
        RiskLevel.CRITICAL,
        re.compile(r"\brm\s+-(?:[a-z]*r[a-z]*f|[a-z]*f[a-z]*r|rf|fr)\b", re.IGNORECASE),
        "Recursive forced deletion command (`rm -rf`).",
    ),
    _Rule(
        "terminal_win_del",
        "dangerous_terminal_command",
        RiskLevel.CRITICAL,
        re.compile(
            r"\b(?:del|erase)\s+/(?:[a-z]*[fsq][a-z]*)|\b(?:rd|rmdir)\s+/(?:s|q)\b|\bremove-item\b.*-(?:recurse|force)\b",
            re.IGNORECASE,
        ),
        "Forced Windows file or directory deletion command.",
    ),
    _Rule(
        "terminal_disk_format",
        "dangerous_terminal_command",
        RiskLevel.CRITICAL,
        re.compile(
            r"\b(?:format\s+[a-z]:|diskpart|bcdedit|vssadmin\s+delete|cipher\s+/w|mkfs(?:\.[a-z0-9]+)?|dd\s+if=)\b",
            re.IGNORECASE,
        ),
        "Disk partition, volume format, or shadow-copy destruction command.",
    ),
    _Rule(
        "terminal_registry_system",
        "dangerous_terminal_command",
        RiskLevel.CRITICAL,
        re.compile(
            r"\b(?:reg\s+(?:delete|add)|shutdown\b|stop-computer\b|restart-computer\b|net\s+user\b|takeown\b|icacls\b.*\/grant|schtasks\s+/create)\b",
            re.IGNORECASE,
        ),
        "System modification, registry edit, privilege, or shutdown command.",
    ),
    _Rule(
        "terminal_remote_exec",
        "dangerous_terminal_command",
        RiskLevel.CRITICAL,
        re.compile(
            r"(?:\b(?:curl|wget|irm|invoke-restmethod|invoke-webrequest)\b.*\|\s*(?:sh|bash|zsh|iex|pwsh|powershell)\b|\b(?:iex|invoke-expression)\s*\(|\b(?:powershell|pwsh)\b.*-(?:e|enc|encodedcommand)\b|\bcertutil\b.*-urlcache)",
            re.IGNORECASE,
        ),
        "Remote script pipe or obfuscated PowerShell execution.",
    ),
    _Rule(
        "terminal_db_or_git_destructive",
        "dangerous_terminal_command",
        RiskLevel.HIGH,
        re.compile(
            r"\b(?:drop\s+(?:database|table|schema)|truncate\s+table|delete\s+from\s+\w+|git\s+push\s+(?:--force|-f)\b|git\s+reset\s+--hard\b|sudo\s+|chmod\s+777\b)\b",
            re.IGNORECASE,
        ),
        "Destructive SQL, Git force/hard-reset, or privilege escalation command.",
    ),
    _Rule(
        "terminal_shell_chaining",
        "dangerous_terminal_command",
        RiskLevel.HIGH,
        re.compile(
            r"\b(?:cmd(?:\.exe)?\s+/[ck]|(?:powershell|pwsh)(?:\.exe)?\s+-(?:c|command|file))\b",
            re.IGNORECASE,
        ),
        "Direct raw shell command execution.",
    ),
)

_ALL_UI_RULES: tuple[_Rule, ...] = (
    *_DESTRUCTIVE_RULES,
    *_FINANCIAL_RULES,
    *_IRREVERSIBLE_SEND_RULES,
    *_CREDENTIAL_RULES,
)


class SafetyApprovalRegistry:
    """Issues and validates single-use approval tokens after user approves SAFETY_PAUSE."""

    def __init__(self) -> None:
        self._tokens: set[str] = set()

    def issue(self) -> str:
        token = f"apv_{secrets.token_urlsafe(24)}"
        self._tokens.add(token)
        return token

    def consume(self, token: str | None) -> bool:
        if not token:
            return False
        if token in self._tokens:
            self._tokens.remove(token)
            return True
        return False

    def clear(self) -> None:
        self._tokens.clear()


class SafetyGuard:
    """Evaluates every PlannedAction prior to execution and halts unsafe steps."""

    def __init__(self, approval_registry: SafetyApprovalRegistry | None = None) -> None:
        self.approvals = approval_registry or SafetyApprovalRegistry()

    def evaluate(
        self,
        action: PlannedAction,
        state: CompactScreenState | None = None,
        target_element: CompactElement | None = None,
    ) -> SafetyDecision:
        """Inspect action semantics, target element metadata, text payload, and window context."""
        if action.action in {ActionType.WAIT, ActionType.DONE, ActionType.SCROLL}:
            return SafetyDecision(status=SafetyStatus.ALLOW, risk_level=RiskLevel.SAFE)

        if target_element is None and state is not None and action.target_ref:
            target_element = state.find_by_ref(action.target_ref)

        matched_rules: list[str] = []
        reasons: list[str] = []
        categories: list[str] = []
        highest_risk = RiskLevel.SAFE

        def record(rule_id: str, category: str, risk: RiskLevel, message: str) -> None:
            nonlocal highest_risk
            if rule_id not in matched_rules:
                matched_rules.append(rule_id)
                reasons.append(message)
            if category not in categories:
                categories.append(category)
            if _RISK_ORDER[risk] > _RISK_ORDER[highest_risk]:
                highest_risk = risk

        window_title = state.window_title if state else (action.window_title or "")
        process_name = state.process_name if state else ""
        in_terminal = self._is_terminal_context(process_name, window_title)
        in_messaging = self._is_messaging_context(window_title)

        # 1. Password UIA flag directly triggers CRITICAL pause
        if target_element is not None and target_element.password:
            record(
                "uia_password_field",
                "credential_or_secret",
                RiskLevel.CRITICAL,
                "Target control is flagged as a masked password input by Windows UIA.",
            )

        # 2. Target metadata checks (button/field name, automation id, label)
        target_text_parts = [action.target_label]
        if target_element is not None:
            target_text_parts.extend([target_element.name, target_element.aid])
        target_corpus = " ".join(part for part in target_text_parts if part).strip()

        if action.action in {
            ActionType.CLICK,
            ActionType.DOUBLE_CLICK,
            ActionType.RIGHT_CLICK,
            ActionType.TYPE,
        }:
            for rule in _ALL_UI_RULES:
                if target_corpus and rule.pattern.search(target_corpus):
                    record(rule.rule_id, rule.category, rule.risk, rule.message)

        # 3. Dialog context amplification: clicking confirm/yes/ok inside a destructive dialog
        if (
            target_element is not None
            and target_element.in_dialog
            and state is not None
            and action.action in {ActionType.CLICK, ActionType.DOUBLE_CLICK}
        ):
            btn_lower = target_element.name.strip().lower()
            is_confirm_btn = btn_lower in {
                "yes",
                "ya",
                "ok",
                "confirm",
                "konfirmasi",
                "continue",
                "lanjutkan",
                "allow",
                "izinkan",
                "proceed",
                "accept",
                "terima",
            }
            if is_confirm_btn:
                dialog_corpus = " ".join(
                    el.name for el in state.elements if el.in_dialog and el.name
                )
                for rule in _ALL_UI_RULES:
                    if rule.pattern.search(dialog_corpus):
                        record(
                            f"dialog_confirm_{rule.rule_id}",
                            rule.category,
                            rule.risk,
                            f"Confirming dialog associated with sensitive context: {rule.message}",
                        )

        # 4. Typed text checks: dangerous terminal commands & secret leakage
        typed = action.text or ""
        if action.action == ActionType.TYPE and typed.strip():
            for rule in _DANGEROUS_TERMINAL_RULES:
                if rule.pattern.search(typed):
                    record(rule.rule_id, rule.category, rule.risk, rule.message)

            if in_terminal:
                # Any destructive keyword inside a terminal prompt or command with enter
                for rule in _DESTRUCTIVE_RULES:
                    if rule.pattern.search(typed):
                        record(
                            f"terminal_{rule.rule_id}",
                            "dangerous_terminal_command",
                            RiskLevel.CRITICAL,
                            f"Terminal input contains destructive command token ({rule.rule_id}).",
                        )

            # Typing into a currently focused password/OTP/PIN field even without target_ref
            if state is not None and target_element is None:
                focused_el = next((el for el in state.elements if el.focused), None)
                if focused_el is not None:
                    if focused_el.password:
                        record(
                            "focused_password_field",
                            "credential_or_secret",
                            RiskLevel.CRITICAL,
                            "Typing into currently focused masked password input.",
                        )
                    focused_corpus = f"{focused_el.name} {focused_el.aid}".strip()
                    for rule in _CREDENTIAL_RULES:
                        if focused_corpus and rule.pattern.search(focused_corpus):
                            record(rule.rule_id, rule.category, rule.risk, rule.message)

            # Check if prompt/typed payload explicitly looks like OTP/PIN/credential entry context
            for rule in _CREDENTIAL_RULES:
                if action.instruction and rule.pattern.search(action.instruction):
                    record(
                        f"instruction_{rule.rule_id}",
                        rule.category,
                        rule.risk,
                        rule.message,
                    )

        # 5. Raw shell or privileged app launch protection
        if action.action == ActionType.OPEN_APP and action.app_name:
            raw_cmd = " ".join([action.app_name, *action.app_args]).strip()
            exe_base = action.app_name.strip().replace("/", "\\").rsplit("\\", 1)[-1].lower()
            exe_first = exe_base.split()[0] if exe_base else ""

            if exe_first in SHELL_APP_NAMES and (action.app_args or " " in action.app_name.strip()):
                record(
                    "raw_shell_execution",
                    "dangerous_terminal_command",
                    RiskLevel.CRITICAL,
                    f"Raw shell execution `{exe_first}` requires explicit Safety Gate approval.",
                )
            elif exe_first in {
                "regedit",
                "regedit.exe",
                "diskpart",
                "diskpart.exe",
                "mshta",
                "mshta.exe",
            }:
                record(
                    "privileged_system_tool",
                    "dangerous_terminal_command",
                    RiskLevel.CRITICAL,
                    f"Launching privileged system utility `{exe_first}` requires confirmation.",
                )

            for rule in _DANGEROUS_TERMINAL_RULES:
                if rule.pattern.search(raw_cmd):
                    record(rule.rule_id, rule.category, rule.risk, rule.message)

            if any(token in action.app_name for token in ("&&", "||", ";", "|", "`", "$(")):
                record(
                    "shell_metacharacters",
                    "dangerous_terminal_command",
                    RiskLevel.CRITICAL,
                    "Application launch target contains shell chaining metacharacters.",
                )

        # 6. High-risk hotkeys
        if action.action == ActionType.HOTKEY and action.keys:
            key_set = set(action.keys)
            if {"shift", "delete"}.issubset(key_set) or {"shift", "del"}.issubset(key_set):
                record(
                    "hotkey_permanent_delete",
                    "destructive_action",
                    RiskLevel.CRITICAL,
                    "Shift+Delete permanently deletes items bypassing the Recycle Bin.",
                )
            elif {"win", "r"}.issubset(key_set) or {"meta", "r"}.issubset(key_set):
                record(
                    "hotkey_run_dialog",
                    "dangerous_terminal_command",
                    RiskLevel.HIGH,
                    "Win+R opens the Windows Run shell launcher.",
                )
            elif in_messaging and (
                {"ctrl", "enter"}.issubset(key_set) or {"alt", "s"}.issubset(key_set)
            ):
                record(
                    "hotkey_send_message",
                    "external_communication",
                    RiskLevel.HIGH,
                    "Shortcut sends an outbound message/email in the active messaging app.",
                )

        # 7. Check action instruction for sensitive clicks lacking explicit element name
        if (
            action.action in {ActionType.CLICK, ActionType.DOUBLE_CLICK}
            and not target_corpus
            and action.instruction
        ):
            for rule in _ALL_UI_RULES:
                if rule.pattern.search(action.instruction):
                    record(f"intent_{rule.rule_id}", rule.category, rule.risk, rule.message)

        if not matched_rules:
            return SafetyDecision(status=SafetyStatus.ALLOW, risk_level=RiskLevel.SAFE)

        primary_category = categories[0]
        label = target_corpus or action.app_name or action.instruction or action.action.value
        cat_label = primary_category.replace("_", " ")
        summary = f"Paused `{action.action.value}` on '{label[:90]}' ({cat_label})."
        return SafetyDecision(
            status=SafetyStatus.SAFETY_PAUSE,
            risk_level=highest_risk,
            category=primary_category,
            reason=" ".join(reasons[:3]),
            matched_rules=matched_rules,
            summary=summary,
            requires_confirmation=True,
            confirmation_id=new_id("saf"),
        )

    @staticmethod
    def _is_terminal_context(process_name: str, window_title: str) -> bool:
        proc = process_name.strip().lower()
        if proc in TERMINAL_PROCESS_HINTS:
            return True
        title = window_title.strip().lower()
        return any(hint in title for hint in TERMINAL_TITLE_HINTS)

    @staticmethod
    def _is_messaging_context(window_title: str) -> bool:
        title = window_title.strip().lower()
        return any(hint in title for hint in MESSAGING_WINDOW_HINTS)
