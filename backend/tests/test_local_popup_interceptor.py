"""Unit tests for zero-token LocalPopupInterceptor."""

from __future__ import annotations

import pytest

from ghost_os.recovery.local_popup_interceptor import LocalPopupInterceptor
from ghost_os.schemas import ActionType, Rect, UIElementNode
from tests.conftest import build_state


def _dialog_node(
    title: str, body: str, buttons: list[str], *, is_password: bool = False
) -> UIElementNode:
    children: list[UIElementNode] = [
        UIElementNode(
            control_type="TextControl",
            name=body,
            rect=Rect(left=420, top=320, right=820, bottom=370),
        )
    ]
    if is_password:
        children.append(
            UIElementNode(
                control_type="EditControl",
                name="Credential",
                is_password=True,
                rect=Rect(left=420, top=375, right=720, bottom=405),
            )
        )
    for idx, label in enumerate(buttons):
        children.append(
            UIElementNode(
                control_type="ButtonControl",
                name=label,
                rect=Rect(left=440 + idx * 120, top=420, right=545 + idx * 120, bottom=455),
                is_keyboard_focusable=True,
            )
        )
    return UIElementNode(
        control_type="WindowControl",
        name=title,
        class_name="#32770",
        is_dialog=True,
        rect=Rect(left=400, top=280, right=860, bottom=480),
        children=children,
    )


def test_intercepts_update_dialog_and_picks_safest_button() -> None:
    interceptor = LocalPopupInterceptor()
    state = build_state(
        [
            _dialog_node(
                "Software Update Available",
                "A new version 4.2 is ready to install.",
                ["Update Now", "OK", "Remind Me Later"],
            )
        ]
    )
    result = interceptor.inspect(state)

    assert result.intercepted is True
    assert result.category == "update_reminder"
    assert result.action is not None
    assert result.action.action == ActionType.CLICK
    assert result.action.source == "local_popup"
    assert result.action.target_label == "Remind Me Later"
    assert result.tokens_saved_estimate > 0


def test_intercepts_cookie_banner_inline_without_modal_flag() -> None:
    interceptor = LocalPopupInterceptor()
    state = build_state(
        [
            UIElementNode(
                control_type="TextControl",
                name="We value your privacy and use cookies to improve experience.",
                rect=Rect(left=120, top=860, right=720, bottom=900),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="Accept All",
                rect=Rect(left=800, top=860, right=910, bottom=900),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="Reject All",
                rect=Rect(left=920, top=860, right=1030, bottom=900),
            ),
        ],
        window_title="Docs - Microsoft Edge",
        process_name="msedge.exe",
    )
    result = interceptor.inspect(state)

    assert result.intercepted is True
    assert result.category == "cookie_banner"
    assert result.action is not None
    assert result.action.target_label == "Reject All"


@pytest.mark.parametrize(
    ("title", "body", "buttons", "expected_btn"),
    [
        ("Quick Tip", "Did you know you can press Ctrl+K?", ["Learn More", "Got It"], "Got It"),
        (
            "Rate This App",
            "Enjoying Notepad? Leave feedback!",
            ["Rate Now", "No, Thanks"],
            "No, Thanks",
        ),
        (
            "Pembaruan Tersedia",
            "What's new in v2.0",
            ["Install", "Ingatkan Nanti"],
            "Ingatkan Nanti",
        ),
        ("Welcome Tour", "Get started with our new workspace", ["Start", "Lewati"], "Lewati"),
        ("Telemetry", "Help improve diagnostics usage statistics", ["Allow", "Not Now"], "Not Now"),
    ],
)
def test_intercepts_whitelisted_benign_popups(
    title: str, body: str, buttons: list[str], expected_btn: str
) -> None:
    interceptor = LocalPopupInterceptor()
    state = build_state([_dialog_node(title, body, buttons)])
    result = interceptor.inspect(state)

    assert result.intercepted is True
    assert result.action is not None
    assert result.action.target_label == expected_btn


@pytest.mark.parametrize(
    ("title", "body", "buttons"),
    [
        (
            "Confirm Delete",
            "Update available — permanently delete old backups?",
            ["Delete", "Cancel"],
        ),
        ("Save Changes", "Do you want to save changes to untitled.txt?", ["Save", "Cancel"]),
        ("Sign In Required", "Enter your password to sync settings.", ["Login", "Cancel"]),
        ("User Account Control", "Allow this app from an unknown publisher?", ["Yes", "No"]),
        (
            "Checkout Confirmation",
            "Confirm payment of $99 for subscription charge.",
            ["Pay", "Close"],
        ),
        ("Windows Security Warning", "Invalid SSL certificate detected.", ["Continue", "Close"]),
        ("Fatal Error", "The application encountered a crash and data loss.", ["OK", "Close"]),
        ("Overwrite File", "Target file already exists. Overwrite?", ["Yes", "Not Now"]),
    ],
)
def test_strictly_vetoes_sensitive_or_destructive_dialogs(
    title: str, body: str, buttons: list[str]
) -> None:
    interceptor = LocalPopupInterceptor()
    state = build_state([_dialog_node(title, body, buttons)])
    result = interceptor.inspect(state)

    assert result.intercepted is False
    assert result.action is None
    assert result.veto_reason.startswith("sensitive_keyword:")


def test_vetoes_dialog_containing_password_control() -> None:
    interceptor = LocalPopupInterceptor()
    state = build_state(
        [
            _dialog_node(
                "Quick Tip",
                "Welcome tour setup",
                ["Skip"],
                is_password=True,
            )
        ]
    )
    result = interceptor.inspect(state)
    assert result.intercepted is False
    assert result.veto_reason == "password_control_present"


def test_ignores_unclassified_dialog() -> None:
    interceptor = LocalPopupInterceptor()
    state = build_state(
        [_dialog_node("Print Options", "Select paper tray and margins.", ["Print", "Cancel"])]
    )
    result = interceptor.inspect(state)
    assert result.intercepted is False
    assert result.action is None
