"""Action execution package with safe coordinate validation and local input drivers."""

from ghost_os.executor.action_executor import (
    ActionExecutor,
    DryRunInputBackend,
    InputBackendProtocol,
    VirtualDesktopBounds,
    Win32InputBackend,
)

__all__ = [
    "ActionExecutor",
    "DryRunInputBackend",
    "InputBackendProtocol",
    "VirtualDesktopBounds",
    "Win32InputBackend",
]
