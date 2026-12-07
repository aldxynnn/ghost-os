"""Unit tests for CompactSerializer & deterministic screen hashing."""

from __future__ import annotations

import json

from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.schemas import Rect, UIElementNode, WindowSnapshot


def _sample_snapshot(
    *,
    editor_value: str = "hello",
    jitter_px: int = 0,
    include_noise: bool = True,
    class_name: str = "Notepad",
) -> WindowSnapshot:
    children: list[UIElementNode] = [
        UIElementNode(
            control_type="ButtonControl",
            name="Save   Draft",
            automation_id="BtnSave",
            rect=Rect(left=100 + jitter_px, top=100, right=200 + jitter_px, bottom=140),
            is_keyboard_focusable=True,
        ),
        UIElementNode(
            control_type="EditControl",
            name="Text Editor",
            value=editor_value,
            rect=Rect(left=100, top=160, right=800, bottom=500),
            is_keyboard_focusable=True,
            has_keyboard_focus=True,
        ),
        UIElementNode(
            control_type="EditControl",
            name="Secret Field",
            value="super-secret-123",
            is_password=True,
            rect=Rect(left=100, top=520, right=400, bottom=555),
            is_keyboard_focusable=True,
        ),
    ]

    if include_noise:
        children.extend(
            [
                # Empty container pane should be pruned
                UIElementNode(
                    control_type="PaneControl",
                    name="",
                    rect=Rect(left=0, top=0, right=1200, bottom=800),
                ),
                # Offscreen node should be pruned
                UIElementNode(
                    control_type="ButtonControl",
                    name="Hidden Offscreen",
                    is_offscreen=True,
                    rect=Rect(left=50, top=50, right=120, bottom=80),
                ),
                # Invisible node should be pruned
                UIElementNode(
                    control_type="ButtonControl",
                    name="Invisible Btn",
                    is_visible=False,
                    rect=Rect(left=50, top=90, right=120, bottom=120),
                ),
                # Zero-size control should be pruned
                UIElementNode(
                    control_type="ButtonControl",
                    name="Tiny",
                    rect=Rect(left=20, top=20, right=21, bottom=21),
                ),
                # Duplicate identical button should be deduplicated
                UIElementNode(
                    control_type="ButtonControl",
                    name="Save Draft",
                    automation_id="BtnSave",
                    rect=Rect(left=100 + jitter_px, top=100, right=200 + jitter_px, bottom=140),
                    is_keyboard_focusable=True,
                ),
                # Outside active window bounds
                UIElementNode(
                    control_type="ButtonControl",
                    name="Way Outside",
                    rect=Rect(left=3500, top=200, right=3600, bottom=240),
                ),
            ]
        )

    return WindowSnapshot(
        window_title="Notes - Notepad",
        process_name="notepad.exe",
        window_rect=Rect(left=0, top=0, right=1200, bottom=800),
        open_windows=["Notes - Notepad", "File Explorer"],
        root=UIElementNode(
            control_type="WindowControl",
            name="Notes - Notepad",
            class_name=class_name,
            rect=Rect(left=0, top=0, right=1200, bottom=800),
            children=children,
        ),
    )


def test_serializer_prunes_noise_deduplicates_and_masks_passwords() -> None:
    serializer = CompactSerializer()
    state = serializer.serialize(_sample_snapshot())

    assert state.raw_node_count == 10
    assert state.kept_node_count == 3
    assert [el.ref for el in state.elements] == ["e1", "e2", "e3"]
    assert state.elements[0].role == "btn"
    assert state.elements[0].name == "Save Draft"  # whitespace normalized

    pw_el = state.elements[2]
    assert pw_el.password is True
    assert pw_el.val == ""  # plaintext password stripped

    compact_json = serializer.to_compact_json(state)
    assert "super-secret-123" not in compact_json
    parsed = json.loads(compact_json)
    assert parsed["win"] == "Notes - Notepad"
    assert len(parsed["els"]) == 3
    assert parsed["els"][0]["r"] == "e1"
    assert parsed["els"][0]["t"] == "btn"


def test_screen_hash_is_deterministic_and_tolerant_to_1px_jitter() -> None:
    serializer = CompactSerializer(coord_bucket=4)
    s1 = serializer.serialize(_sample_snapshot(jitter_px=0))
    s2 = serializer.serialize(_sample_snapshot(jitter_px=0))
    s_jitter = serializer.serialize(_sample_snapshot(jitter_px=1))

    assert s1.screen_hash == s2.screen_hash
    assert len(s1.screen_hash) == 64
    assert s1.screen_hash == s_jitter.screen_hash


def test_structure_hash_stable_while_screen_hash_changes_on_value_edit() -> None:
    serializer = CompactSerializer()
    before = serializer.serialize(_sample_snapshot(editor_value="hello"))
    after = serializer.serialize(_sample_snapshot(editor_value="hello world"))

    assert before.screen_hash != after.screen_hash
    assert before.structure_hash == after.structure_hash


def test_serializer_detects_webview_and_sparse_tree() -> None:
    serializer = CompactSerializer(sparse_interactive_threshold=3)
    snap = WindowSnapshot(
        window_title="Figma Desktop",
        process_name="figma.exe",
        window_rect=Rect(left=0, top=0, right=1440, bottom=900),
        root=UIElementNode(
            control_type="WindowControl",
            name="Figma Desktop",
            class_name="Chrome_RenderWidgetHostHWND",
            rect=Rect(left=0, top=0, right=1440, bottom=900),
            children=[],
        ),
    )
    state = serializer.serialize(snap)
    assert state.has_canvas_or_webview is True
    assert state.is_sparse_tree is True
    assert state.kept_node_count == 0


def test_serializer_respects_max_nodes_and_truncates_long_names() -> None:
    serializer = CompactSerializer(max_nodes=5, max_name_len=20)
    many_buttons = [
        UIElementNode(
            control_type="ButtonControl",
            name=f"Button number {i} with a very verbose accessibility description",
            rect=Rect(left=10, top=10 + i * 30, right=200, bottom=35 + i * 30),
            is_keyboard_focusable=True,
        )
        for i in range(25)
    ]
    snap = WindowSnapshot(
        window_title="Dense App",
        process_name="dense.exe",
        window_rect=Rect(left=0, top=0, right=1200, bottom=1000),
        root=UIElementNode(
            control_type="WindowControl",
            name="Dense App",
            rect=Rect(left=0, top=0, right=1200, bottom=1000),
            children=many_buttons,
        ),
    )
    state = serializer.serialize(snap)
    assert state.kept_node_count == 5
    assert all(len(el.name) <= 20 for el in state.elements)
    assert state.elements[0].name.endswith("…")
