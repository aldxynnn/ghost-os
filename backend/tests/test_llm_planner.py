"""Unit tests for OpenAI-compatible LLMPlanner (Ollama keyless, Gemini, OpenAI)."""

from __future__ import annotations

import json

import httpx
import pytest

from ghost_os.planner.base import PlanRequest
from ghost_os.planner.llm_planner import LLMPlanner, PlannerError, extract_json_object
from ghost_os.schemas import ActionType, AgentMode, Rect, UIElementNode, VisionFrame
from tests.conftest import build_state


def test_extract_json_object_handles_markdown_fences() -> None:
    raw = 'Here is the step:\n```json\n{"action": "click", "target_ref": "e2"}\n```'
    assert extract_json_object(raw) == {"action": "click", "target_ref": "e2"}


async def test_ollama_planner_works_without_api_key_and_grounds_rect() -> None:
    captured_headers: dict[str, str] = {}
    captured_body: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        captured_body.update(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "action": "click",
                                    "target_ref": "e1",
                                    "instruction": "Click Save Draft",
                                    "thought": "Save visible draft",
                                    "confidence": 0.94,
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 110, "completion_tokens": 35, "total_tokens": 145},
            },
        )

    state = build_state(
        [
            UIElementNode(
                control_type="ButtonControl",
                name="Save Draft",
                rect=Rect(left=500, top=600, right=620, bottom=636),
            )
        ]
    )
    planner = LLMPlanner(
        provider="ollama",
        base_url="http://localhost:11434/v1",
        model="qwen2.5:7b-instruct",
        api_key=None,
        transport=httpx.MockTransport(handler),
    )

    assert planner.requires_api_key is False
    result = await planner.plan(
        PlanRequest(prompt="Save draft", mode=AgentMode.AUTO_ACT, step=1, max_steps=5, state=state)
    )

    assert "authorization" not in {k.lower() for k in captured_headers}
    assert captured_body["model"] == "qwen2.5:7b-instruct"
    assert result.action.action == ActionType.CLICK
    assert result.action.target_ref == "e1"
    assert result.action.target_rect == Rect(left=500, top=600, right=620, bottom=636)
    assert result.action.target_label == "Save Draft"
    assert result.tokens_used == 145


async def test_gemini_and_openai_require_api_key() -> None:
    state = build_state([])
    for provider in ("gemini", "openai"):
        planner = LLMPlanner(provider=provider, api_key=None)  # type: ignore[arg-type]
        with pytest.raises(PlannerError, match="requires an API key"):
            await planner.plan(
                PlanRequest(
                    prompt="test", mode=AgentMode.AUTO_ACT, step=1, max_steps=3, state=state
                )
            )


async def test_llm_planner_attaches_vision_frame_and_redacts_api_key_on_error() -> None:
    secret_key = "sk-test-supersecretkey999999"
    seen_multimodal = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen_multimodal
        body = json.loads(request.content.decode("utf-8"))
        content = body["messages"][1]["content"]
        seen_multimodal = isinstance(content, list) and content[1]["type"] == "image_url"
        return httpx.Response(401, text=f"Invalid token {secret_key}")

    planner = LLMPlanner(
        provider="openai",
        api_key=secret_key,
        transport=httpx.MockTransport(handler),
    )
    frame = VisionFrame(
        mime_type="image/jpeg",
        base64_data="AAAA",
        width=640,
        height=360,
        original_width=1280,
        original_height=720,
        byte_size=3,
        reason="empty_uia_tree",
    )
    with pytest.raises(PlannerError) as exc_info:
        await planner.plan(
            PlanRequest(
                prompt="Click canvas",
                mode=AgentMode.AUTO_ACT,
                step=1,
                max_steps=3,
                state=build_state([]),
                vision_frame=frame,
            )
        )

    assert seen_multimodal is True
    assert secret_key not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)
