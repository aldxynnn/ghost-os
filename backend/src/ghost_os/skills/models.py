"""Pydantic v2 schemas and helpers for Semantic Skills (UIA selector + coordinate fallback)."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

from ghost_os.schemas import (
    ActionType,
    CompactElement,
    CompactScreenState,
    PlannedAction,
    Rect,
    utc_now_iso,
)

SKILL_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_SLUG_STRIP_RE = re.compile(r"[^a-z0-9_-]+")
_MULTI_DASH_RE = re.compile(r"-{2,}")
_SKILL_CMD_RE = re.compile(r"^/([a-zA-Z0-9][a-zA-Z0-9_-]{0,63})(?:\s+(.*))?$", re.DOTALL)


def validate_skill_slug(slug: str) -> str:
    """Validate and normalize a skill slug to prevent path traversal and invalid filenames."""
    cleaned = slug.strip().lower().lstrip("/")
    if not SKILL_SLUG_RE.match(cleaned):
        raise ValueError(
            f"Invalid skill slug '{slug}'. Use lowercase letters, numbers, '-' or '_' (max 64)."
        )
    return cleaned


def slugify_skill_name(raw: str) -> str:
    """Convert a human-readable skill name into a safe URL/command slug."""
    cleaned = raw.strip().lower().lstrip("/")
    cleaned = cleaned.replace(" ", "-")
    cleaned = _SLUG_STRIP_RE.sub("-", cleaned)
    cleaned = _MULTI_DASH_RE.sub("-", cleaned).strip("-_")
    if not cleaned:
        raise ValueError("Skill name must contain at least one letter or digit.")
    candidate = cleaned[:64].rstrip("-_")
    if not candidate or not candidate[0].isalnum():
        candidate = f"skill-{candidate}"[:64]
    return validate_skill_slug(candidate)


def parse_skill_command(prompt: str) -> tuple[str, str] | None:
    """Parse `/skill-name optional args` from the Command Bar prompt.

    Returns `(normalized_slug, args_text)` when the prompt invokes a slash skill, else `None`.
    """
    stripped = prompt.strip()
    if not stripped.startswith("/") or stripped.startswith("//"):
        return None
    match = _SKILL_CMD_RE.match(stripped)
    if not match:
        return None
    slug = match.group(1).lower()
    args_text = (match.group(2) or "").strip()
    return (slug, args_text)


class UIASelector(BaseModel):
    """Semantic Windows UI Automation selector used to locate controls resiliently."""

    role: str = Field(default="", max_length=64)
    name: str = Field(default="", max_length=256)
    automation_id: str = Field(default="", max_length=256)
    window_title: str = Field(default="", max_length=256)
    process_name: str = Field(default="", max_length=128)
    in_dialog: bool = False

    def is_empty(self) -> bool:
        return not (self.automation_id.strip() or self.name.strip() or self.role.strip())

    def short_label(self) -> str:
        if self.automation_id:
            return f"#{self.automation_id}"
        if self.role and self.name:
            return f"{self.role}[{self.name}]"
        return self.name or self.role or "coords"


class SkillStep(BaseModel):
    """Single recorded semantic step combining UIA selector and coordinate fallback."""

    index: int = Field(ge=1)
    action: ActionType
    selector: UIASelector | None = None
    fallback_rect: Rect | None = None
    fallback_point: tuple[int, int] | None = None
    target_label: str = Field(default="", max_length=200)
    text: str | None = Field(default=None, max_length=4000)
    keys: list[str] = Field(default_factory=list, max_length=6)
    scroll_delta: int = Field(default=0, ge=-2400, le=2400)
    app_name: str | None = Field(default=None, max_length=256)
    app_args: list[str] = Field(default_factory=list, max_length=16)
    window_title: str | None = Field(default=None, max_length=256)
    wait_ms: int = Field(default=250, ge=0, le=15000)
    instruction: str = Field(default="", max_length=320)
    recorded_at: str = Field(default_factory=utc_now_iso)

    @field_validator("keys")
    @classmethod
    def _normalize_keys(cls, keys: list[str]) -> list[str]:
        return [k.strip().lower() for k in keys if k.strip()]


class SkillDefinition(BaseModel):
    """Persisted JSON document representing a reusable GhostOS semantic skill."""

    schema_version: str = Field(default="2.0", max_length=16)
    slug: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=400)
    tags: list[str] = Field(default_factory=list, max_length=12)
    steps: list[SkillStep] = Field(default_factory=list, max_length=100)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    run_count: int = Field(default=0, ge=0)
    last_run_at: str | None = None
    source_prompt: str = Field(default="", max_length=500)

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        return validate_skill_slug(value)

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, tags: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for tag in tags:
            cleaned = tag.strip().lower()[:32]
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                out.append(cleaned)
        return out

    def to_summary(self) -> SkillSummary:
        return SkillSummary(
            slug=self.slug,
            name=self.name,
            description=self.description,
            step_count=len(self.steps),
            tags=list(self.tags),
            run_count=self.run_count,
            updated_at=self.updated_at,
            last_run_at=self.last_run_at,
        )


class SkillSummary(BaseModel):
    """Lightweight skill listing entry displayed in the Command Bar & Skill Drawer."""

    slug: str
    name: str
    description: str = ""
    step_count: int = 0
    tags: list[str] = Field(default_factory=list)
    run_count: int = 0
    updated_at: str = Field(default_factory=utc_now_iso)
    last_run_at: str | None = None


class RecordingStatus(BaseModel):
    """Live recording telemetry returned to the HUD."""

    recording: bool = False
    watch_os: bool = False
    name: str = ""
    slug: str = ""
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    started_at: str | None = None
    step_count: int = 0
    steps: list[SkillStep] = Field(default_factory=list)


def find_element_at_point(
    state: CompactScreenState | None, point: tuple[int, int] | None
) -> CompactElement | None:
    """Return the smallest visible UIA element containing screen point `(x, y)`."""
    if state is None or point is None:
        return None
    px, py = point
    hits = [
        el
        for el in state.elements
        if el.rect.left <= px <= el.rect.right and el.rect.top <= py <= el.rect.bottom
    ]
    if not hits:
        return None
    # Prefer deepest / smallest bounding box so specific buttons beat parent panels
    return min(hits, key=lambda el: (el.rect.area, -el.depth))


def build_selector_from_element(
    element: CompactElement | None, state: CompactScreenState | None = None
) -> UIASelector | None:
    """Create a resilient UIASelector from a CompactElement and enclosing window metadata."""
    if element is None:
        return None
    return UIASelector(
        role=element.role,
        name=element.name[:256],
        automation_id=element.aid[:256],
        window_title=(state.window_title if state else "")[:256],
        process_name=(state.process_name if state else "")[:128],
        in_dialog=element.in_dialog,
    )


def build_skill_step_from_action(
    index: int,
    action: PlannedAction,
    state: CompactScreenState | None = None,
    *,
    point: tuple[int, int] | None = None,
) -> SkillStep:
    """Build a semantic SkillStep from a PlannedAction + observed CompactScreenState.

    Never stores plaintext password input when targeting a UIA password field.
    """
    matched: CompactElement | None = None
    if state is not None:
        matched = state.find_by_ref(action.target_ref)
        if matched is None and point is not None:
            matched = find_element_at_point(state, point)
        if matched is None and action.target_rect is not None:
            matched = find_element_at_point(state, action.target_rect.center)

    selector = build_selector_from_element(matched, state)
    if selector is None and action.target_label:
        selector = UIASelector(
            name=action.target_label[:256],
            window_title=(state.window_title if state else "")[:256],
            process_name=(state.process_name if state else "")[:128],
        )

    fallback_rect = action.target_rect or (matched.rect if matched is not None else None)
    fallback_point = point or (fallback_rect.center if fallback_rect is not None else None)

    safe_text = action.text
    if matched is not None and matched.password and safe_text:
        safe_text = "{{input}}"

    label = action.target_label or (matched.name if matched else "") or action.app_name or ""
    instruction = action.instruction or (
        f"{action.action.value.replace('_', ' ').title()} {label}".strip()
    )

    return SkillStep(
        index=index,
        action=action.action,
        selector=selector if (selector and not selector.is_empty()) else None,
        fallback_rect=fallback_rect,
        fallback_point=fallback_point,
        target_label=label[:200],
        text=safe_text,
        keys=list(action.keys),
        scroll_delta=action.scroll_delta,
        app_name=action.app_name,
        app_args=list(action.app_args),
        window_title=action.window_title or (state.window_title if state else None),
        wait_ms=action.wait_ms,
        instruction=instruction[:320],
    )
