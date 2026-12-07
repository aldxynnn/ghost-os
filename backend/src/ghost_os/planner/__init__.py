"""Planner package: unified interface, OpenAI-compatible LLM client, Ollama discovery, and Mock."""

from ghost_os.planner.base import PlannerProtocol, PlanRequest, PlanResult
from ghost_os.planner.llm_planner import LLMPlanner, PlannerError, extract_json_object
from ghost_os.planner.mock_planner import DEMO_SCENARIOS, MockPlanner
from ghost_os.planner.ollama_discovery import (
    OllamaDiscovery,
    OllamaModel,
    discover_ollama_models,
    ollama_root_from_base_url,
    pick_recommended_model,
)

__all__ = [
    "DEMO_SCENARIOS",
    "LLMPlanner",
    "MockPlanner",
    "OllamaDiscovery",
    "OllamaModel",
    "PlanRequest",
    "PlanResult",
    "PlannerError",
    "PlannerProtocol",
    "discover_ollama_models",
    "extract_json_object",
    "ollama_root_from_base_url",
    "pick_recommended_model",
]
