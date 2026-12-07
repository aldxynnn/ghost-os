"""Unit tests for compressed VisionCapture and Vision Fallback heuristics."""

from __future__ import annotations

import base64

from PIL import Image

from ghost_os.observer.vision_capture import VisionCapture, needs_vision_fallback
from ghost_os.schemas import Rect, UIElementNode
from tests.conftest import build_state


def test_needs_vision_fallback_triggers_appropriately() -> None:
    empty_state = build_state([])
    trigger, reason = needs_vision_fallback(empty_state)
    assert trigger is True
    assert reason == "empty_uia_tree"

    rich_state = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="One",
                rect=Rect(left=10, top=10, right=80, bottom=40),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="Two",
                rect=Rect(left=90, top=10, right=160, bottom=40),
            ),
            UIElementNode(
                control_type="ButtonControl",
                name="Three",
                rect=Rect(left=170, top=10, right=240, bottom=40),
            ),
        ]
    )
    assert needs_vision_fallback(rich_state) == (False, "")

    stalled, stalled_reason = needs_vision_fallback(rich_state, consecutive_no_change=2)
    assert stalled is True
    assert stalled_reason == "stalled_uia_hash_diff"


def test_vision_capture_downscales_and_encodes_jpeg_and_webp() -> None:
    synthetic = Image.new("RGB", (2560, 1440), color=(11, 13, 17))
    cap_jpg = VisionCapture(max_width=1280, quality=65, grab_fn=lambda _r: synthetic)
    frame = cap_jpg.capture(reason="canvas_or_webview_sparse_uia")

    assert frame is not None
    assert frame.mime_type == "image/jpeg"
    assert frame.width == 1280
    assert frame.height == 720
    assert frame.original_width == 2560
    assert frame.byte_size > 0
    assert len(base64.b64decode(frame.base64_data)) == frame.byte_size

    cap_webp = VisionCapture(
        max_width=640, quality=60, image_format="WEBP", grab_fn=lambda _r: synthetic
    )
    frame_w = cap_webp.capture()
    assert frame_w is not None
    assert frame_w.mime_type == "image/webp"
    assert frame_w.width == 640
