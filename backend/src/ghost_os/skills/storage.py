"""Local JSON persistence for Semantic Skills (`%APPDATA%/GhostOS/skills/`)."""

from __future__ import annotations

import logging
import os
import tempfile
import threading
from pathlib import Path

from pydantic import ValidationError

from ghost_os.schemas import utc_now_iso
from ghost_os.skills.models import SkillDefinition, SkillSummary, validate_skill_slug

logger = logging.getLogger(__name__)


def default_skills_dir() -> Path:
    """Resolve the platform-appropriate local skills directory.

    On Windows uses `%APPDATA%/GhostOS/skills/`; falls back cleanly on POSIX CI hosts.
    """
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return Path(appdata) / "GhostOS" / "skills"
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        return Path(xdg) / "GhostOS" / "skills"
    return Path.home() / ".config" / "GhostOS" / "skills"


class SkillStorage:
    """Thread-safe atomic JSON file repository for GhostOS semantic skills."""

    def __init__(self, base_dir: Path | str | None = None) -> None:
        self.base_dir = Path(base_dir) if base_dir is not None else default_skills_dir()
        self._lock = threading.RLock()

    def ensure_dir(self) -> Path:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        return self.base_dir

    def _path_for_slug(self, slug: str) -> Path:
        safe_slug = validate_skill_slug(slug)
        resolved_base = self.base_dir.resolve()
        candidate = (resolved_base / f"{safe_slug}.json").resolve()
        if candidate.parent != resolved_base:
            raise ValueError(f"Refusing path outside skills directory for slug '{slug}'.")
        return candidate

    def exists(self, slug: str) -> bool:
        try:
            path = self._path_for_slug(slug)
        except ValueError:
            return False
        return path.is_file()

    def get_skill(self, slug: str) -> SkillDefinition | None:
        with self._lock:
            try:
                path = self._path_for_slug(slug)
            except ValueError:
                return None
            if not path.is_file():
                return None
            try:
                raw = path.read_text(encoding="utf-8")
                return SkillDefinition.model_validate_json(raw)
            except (OSError, ValidationError) as exc:
                logger.warning("Failed to read skill '%s': %s", path.name, exc)
                return None

    def list_skills(self) -> list[SkillSummary]:
        with self._lock:
            if not self.base_dir.is_dir():
                return []
            summaries: list[SkillSummary] = []
            for path in sorted(self.base_dir.glob("*.json")):
                try:
                    raw = path.read_text(encoding="utf-8")
                    skill = SkillDefinition.model_validate_json(raw)
                    summaries.append(skill.to_summary())
                except (OSError, ValidationError) as exc:
                    logger.warning("Skipping corrupt skill file '%s': %s", path.name, exc)
            return sorted(
                summaries,
                key=lambda s: (-s.run_count, s.updated_at, s.slug),
                reverse=False,
            )

    def save_skill(self, skill: SkillDefinition) -> SkillDefinition:
        with self._lock:
            self.ensure_dir()
            path = self._path_for_slug(skill.slug)
            now = utc_now_iso()
            existing = self.get_skill(skill.slug)
            reindexed_steps = [
                step.model_copy(update={"index": idx})
                for idx, step in enumerate(skill.steps, start=1)
            ]
            prev_last_run = existing.last_run_at if existing else None
            normalized = skill.model_copy(
                update={
                    "steps": reindexed_steps,
                    "created_at": existing.created_at if existing else skill.created_at or now,
                    "updated_at": now,
                    "run_count": max(skill.run_count, existing.run_count if existing else 0),
                    "last_run_at": skill.last_run_at or prev_last_run,
                }
            )
            payload = normalized.model_dump_json(indent=2) + "\n"
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{normalized.slug}-",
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
            return normalized

    def delete_skill(self, slug: str) -> bool:
        with self._lock:
            try:
                path = self._path_for_slug(slug)
            except ValueError:
                return False
            if not path.is_file():
                return False
            path.unlink()
            return True

    def record_run(self, slug: str) -> SkillDefinition | None:
        """Increment run counter and update `last_run_at` timestamp."""
        with self._lock:
            skill = self.get_skill(slug)
            if skill is None:
                return None
            updated = skill.model_copy(
                update={
                    "run_count": skill.run_count + 1,
                    "last_run_at": utc_now_iso(),
                }
            )
            return self.save_skill(updated)
