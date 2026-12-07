"""Unit tests for zero-token StartStateNormalizer."""

from __future__ import annotations

from ghost_os.recovery.start_state_normalizer import StartStateNormalizer
from ghost_os.schemas import ActionType
from tests.conftest import build_state


def test_normalizer_skips_when_target_already_focused() -> None:
    normalizer = StartStateNormalizer()
    state = build_state([], window_title="notes.txt - Notepad", process_name="notepad.exe")
    res = normalizer.normalize("Write summary in Notepad", state)
    assert res.status == "already_focused"
    assert res.target_app == "Notepad"
    assert res.action is None


def test_normalizer_focuses_existing_open_window_locally() -> None:
    normalizer = StartStateNormalizer()
    state = build_state(
        [],
        window_title="Home - File Explorer",
        process_name="explorer.exe",
        open_windows=["Home - File Explorer", "Untitled - Notepad"],
    )
    res = normalizer.normalize("Buka catatan lalu tulis rapat", state)
    assert res.status == "focus_window"
    assert res.action is not None
    assert res.action.action == ActionType.FOCUS_WINDOW
    assert res.action.source == "local_normalizer"
    assert res.action.window_title == "Untitled - Notepad"
    assert res.tokens_saved_estimate > 0


def test_normalizer_launches_closed_app_locally() -> None:
    normalizer = StartStateNormalizer()
    state = build_state(
        [],
        window_title="Home - File Explorer",
        process_name="explorer.exe",
        open_windows=["Home - File Explorer"],
    )
    res = normalizer.normalize("Buka kalkulator dan hitung 12 * 8", state)
    assert res.status == "open_app"
    assert res.action is not None
    assert res.action.action == ActionType.OPEN_APP
    assert res.action.app_name == "calc.exe"
    assert res.tokens_saved_estimate > 0


def test_normalizer_prefers_already_focused_app_over_in_app_settings_word() -> None:
    normalizer = StartStateNormalizer()
    state = build_state([], window_title="Untitled - Notepad", process_name="notepad.exe")
    res = normalizer.normalize("Guide me to edit draft and open Settings in Notepad", state)
    assert res.status == "already_focused"
    assert res.target_app == "Notepad"
    assert res.action is None
