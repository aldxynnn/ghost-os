"""Desktop observation package: Windows UI Automation, compact serialization & vision capture."""

from ghost_os.observer.compact_serializer import CompactSerializer, compute_screen_hash
from ghost_os.observer.uia_observer import (
    MockObserver,
    ObserverProtocol,
    WindowsUIAObserver,
    create_default_observer,
)
from ghost_os.observer.vision_capture import VisionCapture, needs_vision_fallback

__all__ = [
    "CompactSerializer",
    "MockObserver",
    "ObserverProtocol",
    "VisionCapture",
    "WindowsUIAObserver",
    "compute_screen_hash",
    "create_default_observer",
    "needs_vision_fallback",
]
