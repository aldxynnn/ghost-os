"""Windows UI Automation observer with safe cross-platform protocol & deterministic mock."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from typing import Any, Protocol

from ghost_os.schemas import Rect, UIElementNode, WindowSnapshot

logger = logging.getLogger(__name__)


class ObserverProtocol(Protocol):
    """Contract implemented by live Windows UIA observer and test/demo mocks."""

    def capture(self) -> WindowSnapshot:
        """Capture the current foreground window Accessibility Tree."""
        ...

    def list_open_windows(self) -> list[str]:
        """Return titles of visible top-level windows."""
        ...


def _safe_rect(raw_rect: Any) -> Rect:
    """Convert a uiautomation Rect into a valid clamped GhostOS Rect."""
    try:
        left = int(getattr(raw_rect, "left", 0))
        top = int(getattr(raw_rect, "top", 0))
        right = int(getattr(raw_rect, "right", left))
        bottom = int(getattr(raw_rect, "bottom", top))
    except (TypeError, ValueError):
        return Rect(left=0, top=0, right=0, bottom=0)
    if right < left:
        right = left
    if bottom < top:
        bottom = top
    return Rect(left=left, top=top, right=right, bottom=bottom)


def _extract_value(control: Any) -> str:
    """Best-effort value extraction using UIA ValuePattern without blocking."""
    try:
        pattern = control.GetValuePattern()
        if pattern is not None:
            val = pattern.Value
            return str(val) if val is not None else ""
    except Exception:
        return ""
    return ""


def _resolve_process_name(pid: int) -> str:
    """Resolve process executable basename on Windows without external psutil dependency."""
    if sys.platform != "win32" or pid <= 0:
        return ""
    try:
        import ctypes
        from ctypes import wintypes

        process_query_limited = 0x1000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(process_query_limited, False, pid)
        if not handle:
            return ""
        try:
            buf_len = wintypes.DWORD(260)
            buf = ctypes.create_unicode_buffer(260)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(buf_len)):
                full_path = buf.value
                return full_path.rsplit("\\", 1)[-1]
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return ""
    return ""


class WindowsUIAObserver:
    """Fast depth-bounded Windows UI Automation Accessibility Tree reader."""

    def __init__(self, *, max_depth: int = 8, max_raw_nodes: int = 600) -> None:
        self.max_depth = max_depth
        self.max_raw_nodes = max_raw_nodes

    def list_open_windows(self) -> list[str]:
        if sys.platform != "win32":
            return []
        try:
            import uiautomation as auto

            with auto.UIAutomationInitializerInThread(debug=False):
                root = auto.GetRootControl()
                titles: list[str] = []
                for child in root.GetChildren():
                    name = (child.Name or "").strip()
                    if name and not getattr(child, "IsOffscreen", False):
                        titles.append(name)
                return titles[:40]
        except Exception as exc:
            logger.warning("UIA list_open_windows failed: %s", exc)
            return []

    def capture(self) -> WindowSnapshot:
        """Capture the active foreground window using Windows UI Automation."""
        if sys.platform != "win32":
            logger.debug("Non-Windows platform detected; returning empty WindowSnapshot.")
            return WindowSnapshot(window_title="Unavailable (non-Windows)", process_name="none")

        try:
            import uiautomation as auto
        except ImportError:
            logger.warning("`uiautomation` package not installed; returning empty snapshot.")
            return WindowSnapshot(window_title="UIA Not Installed", process_name="none")

        with auto.UIAutomationInitializerInThread(debug=False):
            fg = auto.GetForegroundControl()
            if fg is None:
                return WindowSnapshot(window_title="", process_name="")

            top_win = self._find_top_level_window(fg)
            title = (getattr(top_win, "Name", "") or "").strip()
            pid = int(getattr(top_win, "ProcessId", 0) or 0)
            hwnd = int(getattr(top_win, "NativeWindowHandle", 0) or 0)
            proc_name = _resolve_process_name(pid)
            win_rect = _safe_rect(getattr(top_win, "BoundingRectangle", None))

            visited = 0

            def walk(ctrl: Any, depth: int) -> UIElementNode:
                nonlocal visited
                visited += 1
                ctrl_type = str(getattr(ctrl, "ControlTypeName", "Unknown") or "Unknown")
                class_name = str(getattr(ctrl, "ClassName", "") or "")
                is_password = bool(getattr(ctrl, "IsPassword", False))
                value = ""
                if not is_password and ctrl_type in {
                    "EditControl",
                    "ComboBoxControl",
                    "DocumentControl",
                }:
                    value = _extract_value(ctrl)

                children_nodes: list[UIElementNode] = []
                if depth < self.max_depth and visited < self.max_raw_nodes:
                    try:
                        for child in ctrl.GetChildren():
                            if visited >= self.max_raw_nodes:
                                break
                            children_nodes.append(walk(child, depth + 1))
                    except Exception as exc:
                        logger.debug("Skipping inaccessible UIA child subtree: %s", exc)

                return UIElementNode(
                    control_type=ctrl_type,
                    name=str(getattr(ctrl, "Name", "") or ""),
                    automation_id=str(getattr(ctrl, "AutomationId", "") or ""),
                    class_name=class_name,
                    value=value,
                    rect=_safe_rect(getattr(ctrl, "BoundingRectangle", None)),
                    is_enabled=bool(getattr(ctrl, "IsEnabled", True)),
                    is_offscreen=bool(getattr(ctrl, "IsOffscreen", False)),
                    is_visible=not bool(getattr(ctrl, "IsOffscreen", False)),
                    is_keyboard_focusable=bool(getattr(ctrl, "IsKeyboardFocusable", False)),
                    has_keyboard_focus=bool(getattr(ctrl, "HasKeyboardFocus", False)),
                    is_password=is_password,
                    is_dialog=(
                        ctrl_type == "WindowControl"
                        and ("#32770" in class_name or "dialog" in class_name.lower())
                    ),
                    children=children_nodes,
                )

            root_node = walk(top_win, 0)
            open_windows: list[str] = []
            try:
                desktop = auto.GetRootControl()
                for child in desktop.GetChildren():
                    cname = (getattr(child, "Name", "") or "").strip()
                    if cname and not bool(getattr(child, "IsOffscreen", False)):
                        open_windows.append(cname)
            except Exception as exc:
                logger.debug("Skipping desktop window enumeration error: %s", exc)

            return WindowSnapshot(
                window_title=title,
                process_name=proc_name,
                window_handle=hwnd,
                window_rect=win_rect,
                open_windows=open_windows[:30],
                root=root_node,
            )

    @staticmethod
    def _find_top_level_window(control: Any) -> Any:
        current = control
        for _ in range(16):
            parent = None
            try:
                parent = current.GetParentControl()
            except Exception:
                break
            if parent is None:
                break
            if getattr(parent, "ControlTypeName", "") == "PaneControl" and (
                getattr(parent, "Name", "") in {"Desktop 1", "Desktop"}
            ):
                break
            if (
                getattr(current, "ControlTypeName", "") == "WindowControl"
                and getattr(parent, "NativeWindowHandle", 0) == 0
            ):
                break
            current = parent
        return current


class MockObserver:
    """In-memory programmable observer for offline demos and deterministic testing."""

    def __init__(
        self,
        snapshots: list[WindowSnapshot] | None = None,
        dynamic_factory: Callable[[int], WindowSnapshot] | None = None,
    ) -> None:
        self._snapshots = snapshots or [build_demo_desktop_snapshot()]
        self._factory = dynamic_factory
        self._index = 0
        self.capture_count = 0

    def push_snapshot(self, snapshot: WindowSnapshot) -> None:
        self._snapshots.append(snapshot)

    def reset(self, snapshots: list[WindowSnapshot] | None = None) -> None:
        if snapshots is not None:
            self._snapshots = snapshots
        self._index = 0
        self.capture_count = 0

    def advance(self) -> None:
        if self._index < len(self._snapshots) - 1:
            self._index += 1

    def capture(self) -> WindowSnapshot:
        idx = self.capture_count
        self.capture_count += 1
        if self._factory is not None:
            return self._factory(idx)
        return self._snapshots[min(self._index, len(self._snapshots) - 1)]

    def list_open_windows(self) -> list[str]:
        current = self._snapshots[min(self._index, len(self._snapshots) - 1)]
        return list(current.open_windows)


def build_demo_desktop_snapshot(
    *,
    window_title: str = "Untitled - Notepad",
    process_name: str = "notepad.exe",
    editor_text: str = "",
    include_update_popup: bool = False,
    include_delete_button: bool = False,
) -> WindowSnapshot:
    """Create a realistic synthetic Windows snapshot for offline Mock Mode demos."""
    children: list[UIElementNode] = [
        UIElementNode(
            control_type="MenuItemControl",
            name="File",
            automation_id="MenuFile",
            rect=Rect(left=140, top=118, right=186, bottom=146),
            is_keyboard_focusable=True,
        ),
        UIElementNode(
            control_type="MenuItemControl",
            name="Edit",
            automation_id="MenuEdit",
            rect=Rect(left=192, top=118, right=238, bottom=146),
            is_keyboard_focusable=True,
        ),
        UIElementNode(
            control_type="ButtonControl",
            name="Settings",
            automation_id="SettingsButton",
            rect=Rect(left=1120, top=116, right=1162, bottom=148),
            is_keyboard_focusable=True,
        ),
        UIElementNode(
            control_type="EditControl",
            name="Text Editor",
            automation_id="RichEditD2DPT",
            value=editor_text,
            rect=Rect(left=140, top=156, right=1164, bottom=690),
            is_keyboard_focusable=True,
            has_keyboard_focus=not include_update_popup,
        ),
        UIElementNode(
            control_type="ButtonControl",
            name="Save Draft",
            automation_id="SaveDraftBtn",
            rect=Rect(left=960, top=700, right=1060, bottom=734),
            is_keyboard_focusable=True,
        ),
    ]

    if include_delete_button:
        children.append(
            UIElementNode(
                control_type="ButtonControl",
                name="Delete Permanently",
                automation_id="BtnDeleteAll",
                rect=Rect(left=780, top=700, right=944, bottom=734),
                is_keyboard_focusable=True,
            )
        )

    if include_update_popup:
        children.append(
            UIElementNode(
                control_type="WindowControl",
                name="Update Available — What's New",
                class_name="#32770",
                is_dialog=True,
                rect=Rect(left=430, top=290, right=870, bottom=490),
                children=[
                    UIElementNode(
                        control_type="TextControl",
                        name="A new version is ready to install. Would you like to update now?",
                        rect=Rect(left=460, top=335, right=840, bottom=390),
                    ),
                    UIElementNode(
                        control_type="ButtonControl",
                        name="Update Now",
                        automation_id="BtnUpdateNow",
                        rect=Rect(left=640, top=425, right=740, bottom=460),
                        is_keyboard_focusable=True,
                    ),
                    UIElementNode(
                        control_type="ButtonControl",
                        name="Remind Me Later",
                        automation_id="BtnRemindLater",
                        rect=Rect(left=750, top=425, right=850, bottom=460),
                        is_keyboard_focusable=True,
                    ),
                ],
            )
        )

    return WindowSnapshot(
        window_title=window_title,
        process_name=process_name,
        window_handle=0x10A42,
        window_rect=Rect(left=120, top=80, right=1180, bottom=760),
        open_windows=[window_title, "File Explorer", "Windows Terminal", "Microsoft Edge"],
        root=UIElementNode(
            control_type="WindowControl",
            name=window_title,
            class_name="Notepad",
            rect=Rect(left=120, top=80, right=1180, bottom=760),
            children=children,
        ),
    )


def create_default_observer(*, max_depth: int = 8, use_mock: bool = False) -> ObserverProtocol:
    """Instantiate live Windows UIA observer on Win32 or MockObserver for offline demo."""
    if use_mock or sys.platform != "win32":
        return MockObserver()
    return WindowsUIAObserver(max_depth=max_depth)
