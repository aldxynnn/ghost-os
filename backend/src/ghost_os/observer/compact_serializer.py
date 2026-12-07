"""Token-efficient UI Automation tree serializer with deterministic SHA-256 screen hashing."""

from __future__ import annotations

import hashlib
import json
import re

from ghost_os.schemas import (
    CompactElement,
    CompactScreenState,
    UIElementNode,
    WindowSnapshot,
)

# Short role aliases shrink LLM token payload by ~60-75% compared to raw UIA names.
ROLE_MAP: dict[str, str] = {
    "buttoncontrol": "btn",
    "button": "btn",
    "editcontrol": "edit",
    "edit": "edit",
    "textbox": "edit",
    "documentcontrol": "doc",
    "document": "doc",
    "hyperlinkcontrol": "link",
    "hyperlink": "link",
    "link": "link",
    "menuitemcontrol": "menu",
    "menuitem": "menu",
    "menucontrol": "menu_bar",
    "menubarcontrol": "menu_bar",
    "tabitemcontrol": "tab",
    "tabitem": "tab",
    "checkboxcontrol": "chk",
    "checkbox": "chk",
    "radiobuttoncontrol": "radio",
    "radiobutton": "radio",
    "comboboxcontrol": "combo",
    "combobox": "combo",
    "listitemcontrol": "item",
    "listitem": "item",
    "treeitemcontrol": "tree",
    "treeitem": "tree",
    "textcontrol": "txt",
    "text": "txt",
    "imagecontrol": "img",
    "image": "img",
    "windowcontrol": "win",
    "window": "win",
    "dialogcontrol": "dlg",
    "dialog": "dlg",
    "panecontrol": "pane",
    "pane": "pane",
    "groupcontrol": "grp",
    "group": "grp",
    "toolbarcontrol": "toolbar",
    "scrollbarcontrol": "scroll",
    "slidercontrol": "slider",
    "splitbuttoncontrol": "split_btn",
    "datagridcontrol": "grid",
    "dataitemcontrol": "row",
    "tablecontrol": "table",
    "headeritemcontrol": "hdr",
    "customcontrol": "custom",
}

INTERACTIVE_ROLES: frozenset[str] = frozenset(
    {
        "btn",
        "edit",
        "doc",
        "link",
        "menu",
        "tab",
        "chk",
        "radio",
        "combo",
        "item",
        "tree",
        "slider",
        "split_btn",
        "row",
    }
)

CONTAINER_ROLES: frozenset[str] = frozenset(
    {"win", "pane", "grp", "toolbar", "menu_bar", "table", "grid"}
)

CANVAS_CLASS_HINTS: tuple[str, ...] = (
    "chrome_renderwidgethosthwnd",
    "webview",
    "edgewebview",
    "cefbrowserwindow",
    "intermediate d3d window",
    "sdl_app",
    "unitywndclass",
    "unrealwindow",
    "qt5qwindowgl",
    "canvas",
)

DIALOG_CLASS_HINTS: tuple[str, ...] = (
    "#32770",
    "dialog",
    "modal",
    "contentdialog",
    "popup",
    "messagedialog",
    "taskdialog",
)

_WHITESPACE_RE = re.compile(r"\s+")


def _normalize_text(value: str, max_len: int) -> str:
    collapsed = _WHITESPACE_RE.sub(" ", value).strip()
    if len(collapsed) <= max_len:
        return collapsed
    return f"{collapsed[: max_len - 1].rstrip()}…"


def normalize_role(control_type: str) -> str:
    """Convert raw UIA ControlTypeName into a compact role token."""
    key = control_type.strip().lower().replace("uia_", "").replace("_", "")
    return ROLE_MAP.get(key, key[:12] or "node")


def _looks_like_dialog(node: UIElementNode, role: str) -> bool:
    if node.is_dialog or role == "dlg":
        return True
    cls_lower = node.class_name.lower()
    return any(hint in cls_lower for hint in DIALOG_CLASS_HINTS)


def _looks_like_canvas_or_webview(node: UIElementNode) -> bool:
    cls_lower = node.class_name.lower()
    name_lower = node.name.lower()
    if any(hint in cls_lower for hint in CANVAS_CLASS_HINTS):
        return True
    return "canvas" in name_lower and node.control_type.lower() in {
        "customcontrol",
        "panecontrol",
        "imagecontrol",
    }


def _rect_intersects(
    a_left: int, a_top: int, a_right: int, a_bottom: int, b: UIElementNode
) -> bool:
    r = b.rect
    return not (r.right <= a_left or r.left >= a_right or r.bottom <= a_top or r.top >= a_bottom)


def compute_screen_hash(
    window_title: str,
    process_name: str,
    elements: list[CompactElement],
    *,
    include_values: bool = True,
    coord_bucket: int = 4,
) -> str:
    """Compute a deterministic SHA-256 hash of a CompactScreenState.

    Coordinates are quantized to `coord_bucket` pixels so 1-2px sub-pixel jitter
    does not create false screen-change positives during verification.
    """

    def bucket(px: int) -> int:
        if coord_bucket <= 1:
            return px
        return round(px / coord_bucket) * coord_bucket

    canonical_elements = []
    for el in elements:
        item: dict[str, object] = {
            "role": el.role,
            "name": el.name,
            "aid": el.aid,
            "rect": [
                bucket(el.rect.left),
                bucket(el.rect.top),
                bucket(el.rect.right),
                bucket(el.rect.bottom),
            ],
            "enabled": el.enabled,
            "dlg": el.in_dialog,
        }
        if include_values:
            item["val"] = "[PW]" if el.password else el.val
            item["focused"] = el.focused
        canonical_elements.append(item)

    payload = {
        "win": window_title.strip(),
        "proc": process_name.strip().lower(),
        "els": canonical_elements,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


class CompactSerializer:
    """Prunes, normalizes, and hashes a Windows UI Automation tree into compact JSON."""

    def __init__(
        self,
        *,
        max_depth: int = 8,
        max_nodes: int = 160,
        max_name_len: int = 80,
        max_value_len: int = 120,
        min_element_px: int = 4,
        coord_bucket: int = 4,
        sparse_interactive_threshold: int = 3,
    ) -> None:
        self.max_depth = max_depth
        self.max_nodes = max_nodes
        self.max_name_len = max_name_len
        self.max_value_len = max_value_len
        self.min_element_px = min_element_px
        self.coord_bucket = coord_bucket
        self.sparse_interactive_threshold = sparse_interactive_threshold

    def serialize(self, snapshot: WindowSnapshot) -> CompactScreenState:
        """Compress a WindowSnapshot into a deterministic CompactScreenState."""
        elements: list[CompactElement] = []
        seen_signatures: set[tuple[str, str, str, int, int, int, int, bool]] = set()
        raw_count = 0
        has_canvas_or_webview = False
        win_rect = snapshot.window_rect

        def walk(node: UIElementNode, depth: int, inside_dialog: bool) -> None:
            nonlocal raw_count, has_canvas_or_webview
            raw_count += 1

            if depth > self.max_depth:
                return

            if _looks_like_canvas_or_webview(node):
                has_canvas_or_webview = True

            # Skip strictly hidden/offscreen subtrees except dialog roots
            role = normalize_role(node.control_type)
            now_dialog = inside_dialog or _looks_like_dialog(node, role)

            if not node.is_visible or node.is_offscreen:
                return

            if not node.rect.is_visible_size(self.min_element_px) and not node.children:
                return

            # Skip nodes completely outside the active window frame (if window has valid size)
            if (
                depth > 0
                and win_rect.is_visible_size(10)
                and not now_dialog
                and not _rect_intersects(
                    win_rect.left - 8,
                    win_rect.top - 8,
                    win_rect.right + 8,
                    win_rect.bottom + 8,
                    node,
                )
            ):
                return

            clean_name = _normalize_text(node.name, self.max_name_len)
            clean_aid = _normalize_text(node.automation_id, 48)
            clean_val = "" if node.is_password else _normalize_text(node.value, self.max_value_len)

            keep = self._should_keep_node(
                node=node,
                role=role,
                clean_name=clean_name,
                clean_aid=clean_aid,
                clean_val=clean_val,
                is_dialog_root=_looks_like_dialog(node, role),
                depth=depth,
            )

            if keep and len(elements) < self.max_nodes:
                sig = (
                    role,
                    clean_name,
                    clean_val,
                    node.rect.left,
                    node.rect.top,
                    node.rect.right,
                    node.rect.bottom,
                    now_dialog,
                )
                if sig not in seen_signatures:
                    seen_signatures.add(sig)
                    elements.append(
                        CompactElement(
                            ref=f"e{len(elements) + 1}",
                            role=role,
                            name=clean_name,
                            aid=clean_aid,
                            val=clean_val,
                            rect=node.rect,
                            focused=node.has_keyboard_focus,
                            enabled=node.is_enabled,
                            password=node.is_password,
                            in_dialog=now_dialog,
                            depth=depth,
                        )
                    )

            for child in node.children:
                if len(elements) >= self.max_nodes and raw_count > self.max_nodes * 4:
                    break
                walk(child, depth + 1, now_dialog)

        if snapshot.root is not None:
            walk(snapshot.root, 0, False)

        interactive_count = sum(1 for el in elements if el.role in INTERACTIVE_ROLES)
        is_sparse = len(elements) == 0 or interactive_count < self.sparse_interactive_threshold

        screen_hash = compute_screen_hash(
            snapshot.window_title,
            snapshot.process_name,
            elements,
            include_values=True,
            coord_bucket=self.coord_bucket,
        )
        structure_hash = compute_screen_hash(
            snapshot.window_title,
            snapshot.process_name,
            elements,
            include_values=False,
            coord_bucket=self.coord_bucket,
        )

        return CompactScreenState(
            window_title=_normalize_text(snapshot.window_title, 120),
            process_name=_normalize_text(snapshot.process_name, 64),
            window_rect=snapshot.window_rect,
            open_windows=[_normalize_text(w, 80) for w in snapshot.open_windows[:20] if w.strip()],
            elements=elements,
            screen_hash=screen_hash,
            structure_hash=structure_hash,
            raw_node_count=raw_count,
            kept_node_count=len(elements),
            has_canvas_or_webview=has_canvas_or_webview,
            is_sparse_tree=is_sparse,
            captured_at=snapshot.captured_at,
        )

    def to_compact_json(self, state: CompactScreenState) -> str:
        """Render token-minimal minified JSON string for LLM prompts."""
        return json.dumps(state.to_prompt_dict(), separators=(",", ":"), ensure_ascii=False)

    def _should_keep_node(
        self,
        *,
        node: UIElementNode,
        role: str,
        clean_name: str,
        clean_aid: str,
        clean_val: str,
        is_dialog_root: bool,
        depth: int,
    ) -> bool:
        if not node.rect.is_visible_size(self.min_element_px):
            return False
        if is_dialog_root and (clean_name or clean_aid):
            return True
        if role in INTERACTIVE_ROLES:
            return bool(
                clean_name
                or clean_aid
                or clean_val
                or node.is_keyboard_focusable
                or node.has_keyboard_focus
                or node.is_password
            )
        if role == "txt":
            # Keep meaningful static text labels (e.g. dialog messages, status badges)
            return len(clean_name) >= 2 or len(clean_val) >= 2
        if role == "custom":
            return bool((clean_name or clean_aid) and node.is_keyboard_focusable)
        if role in CONTAINER_ROLES:
            return False
        return depth > 0 and bool(clean_name and node.is_keyboard_focusable)
