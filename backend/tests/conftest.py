"""Shared test fixtures and builders for GhostOS backend unit tests."""

from __future__ import annotations

import pytest

from ghost_os.config import GhostSettings
from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.schemas import (
    CompactScreenState,
    Rect,
    UIElementNode,
    WindowSnapshot,
)


@pytest.fixture()
def serializer() -> CompactSerializer:
    return CompactSerializer(max_depth=8, max_nodes=120)


@pytest.fixture()
def mock_settings() -> GhostSettings:
    return GhostSettings(
        host="127.0.0.1",
        port=8765,
        provider="mock",
        model="ghost-mock-v1",
        max_steps=10,
        step_delay_ms=0,
        dry_run=True,
        enable_vision_fallback=True,
        enable_local_popup_interceptor=True,
        enable_start_state_normalizer=True,
    )


def build_state(
    children: list[UIElementNode],
    *,
    window_title: str = "Untitled - Notepad",
    process_name: str = "notepad.exe",
    open_windows: list[str] | None = None,
    window_rect: Rect | None = None,
) -> CompactScreenState:
    rect = window_rect or Rect(left=0, top=0, right=1920, bottom=1080)
    snapshot = WindowSnapshot(
        window_title=window_title,
        process_name=process_name,
        window_rect=rect,
        open_windows=open_windows if open_windows is not None else [window_title],
        root=UIElementNode(
            control_type="WindowControl",
            name=window_title,
            rect=rect,
            children=children,
        ),
    )
    return CompactSerializer().serialize(snapshot)
