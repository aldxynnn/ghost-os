"""Planner protocol and request/result containers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ghost_os.schemas import AgentMode, CompactScreenState, PlannedAction, VisionFrame


@dataclass
class PlanRequest:
    """Normalized context delivered to any GhostOS planner backend."""

    prompt: str
    mode: AgentMode
    step: int
    max_steps: int
    state: CompactScreenState
    history: list[str] = field(default_factory=list)
    last_feedback: str = ""
    vision_frame: VisionFrame | None = None


@dataclass
class PlanResult:
    """Structured plan step plus usage telemetry."""

    action: PlannedAction
    tokens_used: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    model: str = ""
    used_vision: bool = False


class PlannerProtocol(Protocol):
    """Async contract implemented by LLMPlanner and MockPlanner."""

    async def plan(self, request: PlanRequest) -> PlanResult:
        """Select the next single PlannedAction for the current desktop observation."""
        ...
