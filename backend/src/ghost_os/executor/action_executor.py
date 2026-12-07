"""OS action executor with coordinate bounds verification and raw-shell protection."""

from __future__ import annotations

import logging
import shutil
import subprocess  # nosec B404 - strictly shell=False with SafetyGate checks
import sys
import time
from dataclasses import dataclass
from typing import Protocol

from ghost_os.safety.safety_guard import SHELL_APP_NAMES, SafetyApprovalRegistry
from ghost_os.schemas import ActionType, ExecutionResult, PlannedAction, Rect

logger = logging.getLogger(__name__)

_SHELL_METACHARS: tuple[str, ...] = ("&&", "||", ";", "|", "`", "$(", "\n", "\r")

SAFE_APP_ALIASES: dict[str, str] = {
    "notepad": "notepad.exe",
    "catatan": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "kalkulator": "calc.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "taskmgr": "taskmgr.exe",
    "task manager": "taskmgr.exe",
    "snipping tool": "snippingtool.exe",
    "settings": "ms-settings:",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
}

_VK_CODES: dict[str, int] = {
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "menu": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "meta": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}


@dataclass(frozen=True)
class VirtualDesktopBounds:
    """Bounding box spanning all active Windows monitors."""

    left: int = 0
    top: int = 0
    right: int = 1920
    bottom: int = 1080

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom


def query_virtual_desktop_bounds() -> VirtualDesktopBounds:
    """Query live multi-monitor bounds on Windows; default to 1920x1080 elsewhere."""
    if sys.platform != "win32":
        return VirtualDesktopBounds()
    try:
        import ctypes

        user32 = ctypes.windll.user32
        left = int(user32.GetSystemMetrics(76))  # SM_XVIRTUALSCREEN
        top = int(user32.GetSystemMetrics(77))  # SM_YVIRTUALSCREEN
        width = int(user32.GetSystemMetrics(78))  # SM_CXVIRTUALSCREEN
        height = int(user32.GetSystemMetrics(79))  # SM_CYVIRTUALSCREEN
        if width > 0 and height > 0:
            return VirtualDesktopBounds(left=left, top=top, right=left + width, bottom=top + height)
    except Exception as exc:
        logger.debug("Fallback desktop bounds used: %s", exc)
    return VirtualDesktopBounds()


class InputBackendProtocol(Protocol):
    """Low-level OS interaction backend contract."""

    def click(self, x: int, y: int, *, clicks: int = 1, button: str = "left") -> None: ...
    def type_text(self, text: str) -> None: ...
    def hotkey(self, keys: list[str]) -> None: ...
    def scroll(self, delta: int, *, x: int | None = None, y: int | None = None) -> None: ...
    def open_app(self, executable: str, args: list[str]) -> None: ...
    def focus_window(self, title_substring: str) -> bool: ...


class DryRunInputBackend:
    """Records every dispatched OS call without injecting real hardware input."""

    def __init__(self, *, focus_result: bool = True) -> None:
        self.events: list[dict[str, object]] = []
        self.focus_result = focus_result

    def click(self, x: int, y: int, *, clicks: int = 1, button: str = "left") -> None:
        self.events.append({"op": "click", "x": x, "y": y, "clicks": clicks, "button": button})

    def type_text(self, text: str) -> None:
        self.events.append({"op": "type_text", "length": len(text), "text": text})

    def hotkey(self, keys: list[str]) -> None:
        self.events.append({"op": "hotkey", "keys": list(keys)})

    def scroll(self, delta: int, *, x: int | None = None, y: int | None = None) -> None:
        self.events.append({"op": "scroll", "delta": delta, "x": x, "y": y})

    def open_app(self, executable: str, args: list[str]) -> None:
        self.events.append({"op": "open_app", "executable": executable, "args": list(args)})

    def focus_window(self, title_substring: str) -> bool:
        self.events.append({"op": "focus_window", "title": title_substring})
        return self.focus_result


class Win32InputBackend:
    """Zero-dependency Windows SendInput & EnumWindows driver using ctypes."""

    def _move_cursor(self, x: int, y: int) -> None:
        import ctypes

        ctypes.windll.user32.SetCursorPos(int(x), int(y))

    def click(self, x: int, y: int, *, clicks: int = 1, button: str = "left") -> None:
        import ctypes

        user32 = ctypes.windll.user32
        self._move_cursor(x, y)
        time.sleep(0.02)
        down_flag, up_flag = (0x0008, 0x0010) if button == "right" else (0x0002, 0x0004)
        for i in range(max(1, clicks)):
            user32.mouse_event(down_flag, 0, 0, 0, 0)
            time.sleep(0.015)
            user32.mouse_event(up_flag, 0, 0, 0, 0)
            if i + 1 < clicks:
                time.sleep(0.06)

    def type_text(self, text: str) -> None:
        import ctypes

        user32 = ctypes.windll.user32
        keyeventf_unicode = 0x0004
        keyeventf_keyup = 0x0002

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", ctypes.c_ushort),
                ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
            ]

        class INPUT_UNION(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", ctypes.c_ulong), ("union", INPUT_UNION)]

        extra = ctypes.c_ulong(0)
        for ch in text:
            if ch == "\n":
                self.hotkey(["enter"])
                continue
            code = ord(ch)
            down = INPUT(
                1, INPUT_UNION(ki=KEYBDINPUT(0, code, keyeventf_unicode, 0, ctypes.pointer(extra)))
            )
            up = INPUT(
                1,
                INPUT_UNION(
                    ki=KEYBDINPUT(
                        0, code, keyeventf_unicode | keyeventf_keyup, 0, ctypes.pointer(extra)
                    )
                ),
            )
            arr = (INPUT * 2)(down, up)
            user32.SendInput(2, ctypes.byref(arr), ctypes.sizeof(INPUT))
            time.sleep(0.004)

    def hotkey(self, keys: list[str]) -> None:
        import ctypes

        user32 = ctypes.windll.user32
        vks: list[int] = []
        for raw_key in keys:
            k = raw_key.strip().lower()
            if k in _VK_CODES:
                vks.append(_VK_CODES[k])
            elif len(k) == 1 and k.isalnum():
                vks.append(ord(k.upper()))
            else:
                raise ValueError(f"Unsupported hotkey token: '{raw_key}'")

        for vk in vks:
            user32.keybd_event(vk, 0, 0, 0)
            time.sleep(0.015)
        for vk in reversed(vks):
            user32.keybd_event(vk, 0, 0x0002, 0)
            time.sleep(0.015)

    def scroll(self, delta: int, *, x: int | None = None, y: int | None = None) -> None:
        import ctypes

        if x is not None and y is not None:
            self._move_cursor(x, y)
            time.sleep(0.015)
        ctypes.windll.user32.mouse_event(0x0800, 0, 0, int(delta), 0)

    def open_app(self, executable: str, args: list[str]) -> None:
        if executable.startswith("ms-settings:"):
            import os

            os.startfile(executable)  # type: ignore[attr-defined]  # noqa: S606
            return
        resolved = shutil.which(executable) or executable
        subprocess.Popen(  # noqa: S603
            [resolved, *args],
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )

    def focus_window(self, title_substring: str) -> bool:
        import ctypes

        user32 = ctypes.windll.user32
        target_lower = title_substring.strip().lower()
        found_hwnd: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_cb(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if target_lower in buf.value.lower():
                found_hwnd.append(hwnd)
                return False
            return True

        user32.EnumWindows(enum_cb, 0)
        if not found_hwnd:
            return False
        hwnd = found_hwnd[0]
        sw_restore = 9
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, sw_restore)
        return bool(user32.SetForegroundWindow(hwnd))


class ActionExecutor:
    """High-level safe executor translating PlannedAction into verified OS calls."""

    def __init__(
        self,
        *,
        backend: InputBackendProtocol | None = None,
        bounds: VirtualDesktopBounds | None = None,
        approval_registry: SafetyApprovalRegistry | None = None,
        dry_run: bool = False,
    ) -> None:
        self.dry_run = dry_run or (backend is None and sys.platform != "win32")
        self.backend: InputBackendProtocol = (
            backend
            if backend is not None
            else (DryRunInputBackend() if self.dry_run else Win32InputBackend())
        )
        self._fixed_bounds = bounds
        self.approvals = approval_registry or SafetyApprovalRegistry()

    def get_bounds(self) -> VirtualDesktopBounds:
        return (
            self._fixed_bounds if self._fixed_bounds is not None else query_virtual_desktop_bounds()
        )

    def resolve_safe_center(self, rect: Rect | None) -> tuple[tuple[int, int] | None, str | None]:
        """Compute bounding-box center and verify it sits within active desktop monitors."""
        if rect is None:
            return None, "missing_target_rect"
        if not rect.is_visible_size(2):
            return None, "zero_area_target_rect"
        cx, cy = rect.center
        bounds = self.get_bounds()
        if not bounds.contains(cx, cy):
            return (
                None,
                f"coordinate_out_of_bounds:({cx},{cy}) outside "
                f"[{bounds.left},{bounds.top},{bounds.right},{bounds.bottom})",
            )
        return (cx, cy), None

    def execute(self, action: PlannedAction) -> ExecutionResult:
        """Execute a validated PlannedAction with full coordinate & shell safety guards."""
        started = time.perf_counter()

        try:
            match action.action:
                case ActionType.CLICK | ActionType.DOUBLE_CLICK | ActionType.RIGHT_CLICK:
                    point, err = self.resolve_safe_center(action.target_rect)
                    if err or point is None:
                        return self._fail(action.action, err or "invalid_rect", started)
                    clicks = 2 if action.action == ActionType.DOUBLE_CLICK else 1
                    button = "right" if action.action == ActionType.RIGHT_CLICK else "left"
                    self.backend.click(point[0], point[1], clicks=clicks, button=button)
                    return self._ok(
                        action.action,
                        f"{action.action.value} at ({point[0]}, {point[1]})",
                        started,
                        click_point=point,
                    )

                case ActionType.TYPE:
                    text = action.text or ""
                    if not text:
                        return self._fail(action.action, "empty_text_payload", started)
                    click_point: tuple[int, int] | None = None
                    if action.target_rect is not None:
                        point, err = self.resolve_safe_center(action.target_rect)
                        if err or point is None:
                            return self._fail(action.action, err or "invalid_rect", started)
                        self.backend.click(point[0], point[1], clicks=1, button="left")
                        click_point = point
                    self.backend.type_text(text)
                    return self._ok(
                        action.action,
                        f"Typed {len(text)} characters",
                        started,
                        click_point=click_point,
                    )

                case ActionType.HOTKEY:
                    if not action.keys:
                        return self._fail(action.action, "empty_hotkey_list", started)
                    self.backend.hotkey(action.keys)
                    return self._ok(
                        action.action,
                        f"Pressed hotkey {'+'.join(action.keys)}",
                        started,
                    )

                case ActionType.SCROLL:
                    delta = action.scroll_delta if action.scroll_delta != 0 else -360
                    px: int | None = None
                    py: int | None = None
                    if action.target_rect is not None:
                        point, err = self.resolve_safe_center(action.target_rect)
                        if err or point is None:
                            return self._fail(action.action, err or "invalid_rect", started)
                        px, py = point
                    self.backend.scroll(delta, x=px, y=py)
                    return self._ok(
                        action.action,
                        f"Scrolled delta={delta}",
                        started,
                        click_point=(px, py) if px is not None and py is not None else None,
                    )

                case ActionType.OPEN_APP:
                    return self._execute_open_app(action, started)

                case ActionType.FOCUS_WINDOW:
                    title = (action.window_title or "").strip()
                    if not title:
                        return self._fail(action.action, "missing_window_title", started)
                    focused = self.backend.focus_window(title)
                    if not focused:
                        return self._fail(
                            action.action,
                            "window_not_found",
                            started,
                            message=f"Could not locate visible window matching '{title}'.",
                        )
                    return self._ok(action.action, f"Focused window '{title}'", started)

                case ActionType.WAIT:
                    if not self.dry_run and action.wait_ms > 0:
                        time.sleep(min(action.wait_ms, 5000) / 1000.0)
                    return self._ok(action.action, f"Waited {action.wait_ms}ms", started)

                case ActionType.DONE:
                    return self._ok(action.action, action.instruction or "Task completed", started)

        except Exception as exc:
            logger.exception("Execution failed for %s", action.action.value)
            return self._fail(action.action, "execution_exception", started, message=str(exc))

        return self._fail(action.action, "unsupported_action", started)

    def _execute_open_app(self, action: PlannedAction, started: float) -> ExecutionResult:
        raw_name = (action.app_name or "").strip()
        if not raw_name:
            return self._fail(ActionType.OPEN_APP, "missing_app_name", started)

        if any(meta in raw_name for meta in _SHELL_METACHARS):
            return self._fail(
                ActionType.OPEN_APP,
                "shell_metacharacters_blocked",
                started,
                message="Raw shell chaining metacharacters are forbidden.",
            )

        alias_key = raw_name.lower()
        executable = SAFE_APP_ALIASES.get(alias_key, raw_name)
        exe_base = executable.replace("/", "\\").rsplit("\\", 1)[-1].lower()
        exe_token = exe_base.split()[0] if exe_base else ""

        is_raw_shell = exe_token in SHELL_APP_NAMES and (
            bool(action.app_args) or " " in executable.strip()
        )
        is_privileged = exe_token in {
            "regedit",
            "regedit.exe",
            "diskpart",
            "diskpart.exe",
            "mshta",
            "mshta.exe",
        }

        if is_raw_shell or is_privileged:
            if not self.approvals.consume(action.safety_approval_token):
                return self._fail(
                    ActionType.OPEN_APP,
                    "safety_gate_approval_required",
                    started,
                    message=(
                        f"Blocked raw shell/privileged launch `{exe_token}` "
                        "without verified Safety Gate approval token."
                    ),
                )
        elif " " in executable and alias_key not in SAFE_APP_ALIASES:
            # Split inline arguments safely without shell=True unless it is an existing path
            parts = executable.split()
            first_token = parts[0].replace("/", "\\").rsplit("\\", 1)[-1].lower()
            if first_token in SHELL_APP_NAMES and not self.approvals.consume(
                action.safety_approval_token
            ):
                return self._fail(
                    ActionType.OPEN_APP,
                    "safety_gate_approval_required",
                    started,
                    message="Blocked inline raw shell command without Safety Gate approval.",
                )

        self.backend.open_app(executable, list(action.app_args))
        return self._ok(ActionType.OPEN_APP, f"Launched '{executable}'", started)

    def _ok(
        self,
        action: ActionType,
        message: str,
        started: float,
        *,
        click_point: tuple[int, int] | None = None,
    ) -> ExecutionResult:
        return ExecutionResult(
            success=True,
            action=action,
            message=message,
            click_point=click_point,
            dry_run=self.dry_run,
            duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )

    def _fail(
        self,
        action: ActionType,
        error_code: str,
        started: float,
        *,
        message: str = "",
    ) -> ExecutionResult:
        return ExecutionResult(
            success=False,
            action=action,
            message=message or error_code,
            dry_run=self.dry_run,
            error_code=error_code,
            duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )
