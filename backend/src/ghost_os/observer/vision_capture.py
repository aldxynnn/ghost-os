"""Compressed screenshot capture (`mss` + `Pillow`) for Vision Fallback."""

from __future__ import annotations

import base64
import io
import logging
from collections.abc import Callable
from typing import Literal

from PIL import Image

from ghost_os.schemas import CompactScreenState, Rect, VisionFrame

logger = logging.getLogger(__name__)


def needs_vision_fallback(
    state: CompactScreenState,
    *,
    consecutive_no_change: int = 0,
    min_interactive_nodes: int = 3,
) -> tuple[bool, str]:
    """Decide whether to spend multimodal tokens on a compressed screenshot.

    Vision Fallback is triggered ONLY when UIA is insufficient:
      1. Accessibility tree is completely empty.
      2. Canvas / Electron WebView / Direct3D surface detected with sparse nodes.
      3. Too few interactive nodes are exposed.
      4. Repeated actions yielded no UIA hash diff (possible canvas-rendered state).
    """
    if state.kept_node_count == 0:
        return True, "empty_uia_tree"
    if state.has_canvas_or_webview and state.is_sparse_tree:
        return True, "canvas_or_webview_sparse_uia"
    if state.is_sparse_tree and state.kept_node_count < min_interactive_nodes:
        return True, "sparse_uia_elements"
    if consecutive_no_change >= 2:
        return True, "stalled_uia_hash_diff"
    return False, ""


class VisionCapture:
    """Captures and downscales display regions into token-light JPEG/WebP base64 frames."""

    def __init__(
        self,
        *,
        max_width: int = 1280,
        quality: int = 68,
        image_format: Literal["JPEG", "WEBP"] = "JPEG",
        grab_fn: Callable[[Rect | None], Image.Image] | None = None,
    ) -> None:
        self.max_width = max_width
        self.quality = quality
        self.image_format = image_format
        self._grab_fn = grab_fn

    def capture(self, region: Rect | None = None, *, reason: str = "") -> VisionFrame | None:
        """Capture and compress the desktop or target window region."""
        try:
            img = (
                self._grab_fn(region) if self._grab_fn is not None else self._grab_with_mss(region)
            )
        except Exception as exc:
            logger.warning("Vision capture failed (%s); continuing with UIA only.", exc)
            return None

        return self.compress_image(img, reason=reason)

    def compress_image(self, image: Image.Image, *, reason: str = "") -> VisionFrame:
        """Downscale and encode a PIL Image into a compact VisionFrame."""
        orig_w, orig_h = image.size
        rgb = image.convert("RGB")
        if orig_w > self.max_width and orig_w > 0:
            scale = self.max_width / float(orig_w)
            new_h = max(1, int(round(orig_h * scale)))
            rgb = rgb.resize((self.max_width, new_h), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        save_kwargs: dict[str, object] = {"quality": self.quality, "optimize": True}
        rgb.save(buf, format=self.image_format, **save_kwargs)
        raw_bytes = buf.getvalue()
        mime: Literal["image/jpeg", "image/webp"] = (
            "image/webp" if self.image_format == "WEBP" else "image/jpeg"
        )
        return VisionFrame(
            mime_type=mime,
            base64_data=base64.b64encode(raw_bytes).decode("ascii"),
            width=rgb.width,
            height=rgb.height,
            original_width=orig_w,
            original_height=orig_h,
            byte_size=len(raw_bytes),
            reason=reason,
        )

    @staticmethod
    def _grab_with_mss(region: Rect | None) -> Image.Image:
        import mss

        mss_factory = getattr(mss, "MSS", mss.mss)
        with mss_factory() as sct:
            if region is not None and region.is_visible_size(16):
                monitor = {
                    "left": region.left,
                    "top": region.top,
                    "width": region.width,
                    "height": region.height,
                }
            else:
                # Monitor 1 is primary display (index 0 is virtual full desktop)
                monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            shot = sct.grab(monitor)
            return Image.frombytes("RGB", shot.size, shot.rgb)
