"""Local session history repository backing the HUD Time-Travel Replay Drawer."""

from __future__ import annotations

import contextlib
import logging
import os
import re
import tempfile
import threading
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from ghost_os.schemas import (
    ActionType,
    AgentMode,
    AgentPhase,
    Rect,
    RuntimeMetrics,
    utc_now_iso,
)
from ghost_os.skills.models import SkillStep

logger = logging.getLogger(__name__)

_RUN_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{2,63}$")


def default_history_dir() -> Path:
    """Resolve local directory for session replay snapshots (`%APPDATA%/GhostOS/history/`)."""
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return Path(appdata) / "GhostOS" / "history"
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        return Path(xdg) / "GhostOS" / "history"
    return Path.home() / ".config" / "GhostOS" / "history"


class SessionStepSnapshot(BaseModel):
    """Single scrubbable frame recorded during an agent session."""

    index: int = Field(ge=0)
    step: int = Field(ge=0)
    phase: AgentPhase
    title: str
    detail: str = ""
    source: str = "system"
    action: ActionType | None = None
    target_label: str = ""
    target_rect: Rect | None = None
    prev_rect: Rect | None = None
    window_title: str = ""
    tokens_used: int = 0
    tokens_saved_estimate: int = 0
    verified: bool | None = None
    duration_ms: float = 0.0
    timestamp: str = Field(default_factory=utc_now_iso)
    thumbnail_data_url: str | None = None


class SessionRecord(BaseModel):
    """Full persisted summary and timeline of a completed/stopped GhostOS session."""

    schema_version: str = "2.0"
    run_id: str
    prompt: str
    mode: AgentMode = AgentMode.AUTO_ACT
    final_phase: AgentPhase = AgentPhase.COMPLETED
    status_text: str = ""
    started_at: str = Field(default_factory=utc_now_iso)
    ended_at: str = Field(default_factory=utc_now_iso)
    duration_ms: float = 0.0
    steps_executed: int = 0
    metrics: RuntimeMetrics = Field(default_factory=RuntimeMetrics)
    replan_prompts: list[str] = Field(default_factory=list)
    skill_slug: str | None = None
    timeline: list[SessionStepSnapshot] = Field(default_factory=list)
    recorded_skill_steps: list[SkillStep] = Field(default_factory=list)

    def to_summary(self) -> SessionSummary:
        return SessionSummary(
            run_id=self.run_id,
            prompt=self.prompt,
            mode=self.mode,
            final_phase=self.final_phase,
            status_text=self.status_text,
            started_at=self.started_at,
            ended_at=self.ended_at,
            duration_ms=self.duration_ms,
            steps_executed=self.steps_executed,
            tokens_used=self.metrics.tokens_used,
            tokens_saved_estimate=self.metrics.tokens_saved_estimate,
            local_zero_token_actions=self.metrics.local_zero_token_actions,
            replan_count=len(self.replan_prompts),
            skill_slug=self.skill_slug,
            timeline_count=len(self.timeline),
            has_skill_steps=len(self.recorded_skill_steps) > 0,
        )


class SessionSummary(BaseModel):
    """Compact row displayed inside the Time-Travel Replay session switcher."""

    run_id: str
    prompt: str
    mode: AgentMode
    final_phase: AgentPhase
    status_text: str = ""
    started_at: str
    ended_at: str
    duration_ms: float = 0.0
    steps_executed: int = 0
    tokens_used: int = 0
    tokens_saved_estimate: int = 0
    local_zero_token_actions: int = 0
    replan_count: int = 0
    skill_slug: str | None = None
    timeline_count: int = 0
    has_skill_steps: bool = False


class SessionHistoryStore:
    """Thread-safe local JSON + memory cache for Time-Travel Replay sessions."""

    def __init__(
        self,
        base_dir: Path | str | None = None,
        *,
        max_sessions: int = 40,
        persist_to_disk: bool = True,
    ) -> None:
        self.base_dir = Path(base_dir) if base_dir is not None else default_history_dir()
        self.max_sessions = max(1, max_sessions)
        self.persist_to_disk = persist_to_disk
        self._lock = threading.RLock()
        self._cache: dict[str, SessionRecord] = {}
        if self.persist_to_disk:
            self._load_existing()

    def _path_for_run(self, run_id: str) -> Path:
        cleaned = run_id.strip()
        if not _RUN_ID_RE.match(cleaned):
            raise ValueError(f"Invalid session run_id '{run_id}'.")
        resolved_base = self.base_dir.resolve()
        candidate = (resolved_base / f"{cleaned}.json").resolve()
        if candidate.parent != resolved_base:
            raise ValueError(f"Refusing path outside history directory for run_id '{run_id}'.")
        return candidate

    def _load_existing(self) -> None:
        if not self.base_dir.is_dir():
            return
        for path in self.base_dir.glob("*.json"):
            try:
                rec = SessionRecord.model_validate_json(path.read_text(encoding="utf-8"))
                self._cache[rec.run_id] = rec
            except (OSError, ValidationError) as exc:
                logger.debug("Skipping unreadable session snapshot '%s': %s", path.name, exc)
        self._prune_locked()

    def _prune_locked(self) -> None:
        if len(self._cache) <= self.max_sessions:
            return
        ordered = sorted(self._cache.values(), key=lambda r: r.ended_at, reverse=True)
        for stale in ordered[self.max_sessions :]:
            self._cache.pop(stale.run_id, None)
            if self.persist_to_disk:
                try:
                    path = self._path_for_run(stale.run_id)
                    if path.is_file():
                        path.unlink()
                except (OSError, ValueError):
                    pass

    def save(self, record: SessionRecord) -> SessionRecord:
        with self._lock:
            self._cache[record.run_id] = record
            if self.persist_to_disk:
                try:
                    self.base_dir.mkdir(parents=True, exist_ok=True)
                    path = self._path_for_run(record.run_id)
                    payload = record.model_dump_json(indent=2) + "\n"
                    fd, tmp_name = tempfile.mkstemp(
                        prefix=f".{record.run_id}-",
                        suffix=".tmp",
                        dir=str(self.base_dir),
                    )
                    try:
                        with os.fdopen(fd, "w", encoding="utf-8") as handle:
                            handle.write(payload)
                        os.replace(tmp_name, path)
                    except Exception:
                        if os.path.exists(tmp_name):
                            os.unlink(tmp_name)
                        raise
                except OSError as exc:
                    logger.warning("Could not persist session %s to disk: %s", record.run_id, exc)
            self._prune_locked()
            return record

    def list_summaries(self, limit: int = 30) -> list[SessionSummary]:
        with self._lock:
            ordered = sorted(self._cache.values(), key=lambda r: r.ended_at, reverse=True)
            return [r.to_summary() for r in ordered[: max(1, limit)]]

    def get(self, run_id: str) -> SessionRecord | None:
        with self._lock:
            return self._cache.get(run_id.strip())

    def delete(self, run_id: str) -> bool:
        with self._lock:
            removed = self._cache.pop(run_id.strip(), None) is not None
            if self.persist_to_disk:
                try:
                    path = self._path_for_run(run_id)
                    if path.is_file():
                        path.unlink()
                        removed = True
                except (OSError, ValueError):
                    pass
            return removed

    def clear(self) -> int:
        with self._lock:
            count = len(self._cache)
            self._cache.clear()
            if self.persist_to_disk and self.base_dir.is_dir():
                for path in self.base_dir.glob("*.json"):
                    with contextlib.suppress(OSError):
                        path.unlink()
            return count
