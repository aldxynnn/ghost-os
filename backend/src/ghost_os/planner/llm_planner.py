"""OpenAI-compatible LLM planner supporting Gemini, OpenAI, and local Ollama (keyless)."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

from ghost_os.config import (
    DEFAULT_PROVIDER_BASE_URLS,
    DEFAULT_PROVIDER_MODELS,
    MOCK_MODEL_ID,
    ProviderName,
)
from ghost_os.logging_utils import redact_secrets
from ghost_os.observer.compact_serializer import CompactSerializer
from ghost_os.planner.base import PlanRequest, PlanResult
from ghost_os.schemas import ActionType, AgentMode, PlannedAction, Rect

logger = logging.getLogger(__name__)

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)

_SYSTEM_PROMPT = """You are GhostOS, a precision Windows OS operator & visual co-pilot.
Given the user goal and a compact Accessibility Tree JSON (`r`=ref, `t`=role, `n`=name,
`id`=automationId, `v`=value, `b`=[left,top,right,bottom], `f`=focused, `d`=disabled,
`pw`=password, `dlg`=dialog), return EXACTLY ONE JSON object describing the next minimal action.

Allowed `action` values:
- "click", "double_click", "right_click" (specify `target_ref` from `els`, e.g. "e3")
- "type" (specify `text`, and optionally `target_ref`)
- "hotkey" (specify `keys`, e.g. ["ctrl", "s"])
- "scroll" (specify `scroll_delta`, negative = down, positive = up)
- "open_app" (specify `app_name`, optional `app_args` — NEVER pass unsafe shell commands silently)
- "focus_window" (specify `window_title`)
- "wait" (specify `wait_ms`)
- "done" (when the goal is satisfied; summarize in `instruction`)

Output strictly valid JSON matching:
{
  "action": "click",
  "target_ref": "e4",
  "target_label": "Save Draft",
  "text": null,
  "keys": [],
  "scroll_delta": 0,
  "app_name": null,
  "app_args": [],
  "window_title": null,
  "instruction": "Short human-readable guidance for HUD/AR overlay (<= 90 chars)",
  "thought": "Brief reasoning",
  "confidence": 0.92
}
Return ONLY the JSON object with no markdown prose outside it."""


class PlannerError(RuntimeError):
    """Raised when an external/local planner call fails or yields invalid JSON."""


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object robustly even when wrapped in markdown code fences."""
    cleaned = raw_text.strip()
    if not cleaned:
        raise PlannerError("Planner returned an empty response.")

    fence_match = _CODE_FENCE_RE.search(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError as exc:
            raise PlannerError(f"Failed to decode JSON payload from planner: {exc}") from exc

    raise PlannerError("Planner output did not contain a valid JSON object.")


class LLMPlanner:
    """Async OpenAI-compatible chat completions planner (Gemini / OpenAI / Ollama)."""

    def __init__(
        self,
        *,
        provider: ProviderName = "ollama",
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float = 35.0,
        temperature: float = 0.1,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.provider: ProviderName = provider
        self.base_url = (base_url or "").strip().rstrip("/") or DEFAULT_PROVIDER_BASE_URLS[provider]
        cleaned_model = (model or "").strip()
        if provider != "mock" and cleaned_model == MOCK_MODEL_ID:
            cleaned_model = ""
        self.model = cleaned_model or DEFAULT_PROVIDER_MODELS[provider]
        self._api_key = (api_key or "").strip() or None
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature
        self._transport = transport
        self._serializer = CompactSerializer()

    @property
    def requires_api_key(self) -> bool:
        """Local Ollama and Mock do NOT require an API key."""
        return self.provider in {"gemini", "openai"}

    @property
    def endpoint_url(self) -> str:
        return f"{self.base_url}/chat/completions"

    def build_headers(self) -> dict[str, str]:
        """Build HTTP headers without forcing Authorization on keyless local Ollama."""
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def build_payload(self, request: PlanRequest) -> dict[str, Any]:
        """Construct an OpenAI-compatible chat completions payload (text or multimodal)."""
        compact_json = self._serializer.to_compact_json(request.state)
        mode_note = (
            "Mode is COPILOT_AR: guide the user visually without assuming automatic execution."
            if request.mode == AgentMode.COPILOT_AR
            else "Mode is AUTO_ACT: choose the next precise step to execute."
        )
        history_block = "\n".join(f"- {item}" for item in request.history[-6:]) or "- (none)"
        feedback_block = (
            f"\nRecovery note: {request.last_feedback}" if request.last_feedback else ""
        )

        user_text = (
            f"Goal: {request.prompt}\n"
            f"Step: {request.step}/{request.max_steps} | {mode_note}\n"
            f"Recent steps:\n{history_block}{feedback_block}\n"
            f"Screen UIA JSON:\n{compact_json}"
        )

        if request.vision_frame is not None:
            user_content: Any = [
                {"type": "text", "text": user_text},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": (
                            f"data:{request.vision_frame.mime_type};base64,"
                            f"{request.vision_frame.base64_data}"
                        ),
                        "detail": "low",
                    },
                },
            ]
        else:
            user_content = user_text

        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": 350,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
        }
        if self.provider in {"openai", "gemini"}:
            payload["response_format"] = {"type": "json_object"}
        return payload

    async def plan(self, request: PlanRequest) -> PlanResult:
        """Request the next PlannedAction from the configured OpenAI-compatible endpoint."""
        if self.requires_api_key and not self._api_key:
            raise PlannerError(
                f"Provider '{self.provider}' requires an API key. "
                "Configure it in Settings, or switch to local Ollama or Mock AI."
            )

        started = time.perf_counter()
        payload = self.build_payload(request)
        headers = self.build_headers()

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds, transport=self._transport
            ) as client:
                response = await client.post(self.endpoint_url, headers=headers, json=payload)
        except httpx.RequestError as exc:
            safe_err = redact_secrets(str(exc), (self._api_key or "",))
            raise PlannerError(
                f"Unable to reach {self.provider} endpoint ({self.base_url}): {safe_err}"
            ) from exc

        if response.status_code >= 400:
            body_preview = redact_secrets(response.text[:240], (self._api_key or "",))
            raise PlannerError(
                f"{self.provider} returned HTTP {response.status_code}: {body_preview}"
            )

        try:
            data = response.json()
            choices = data.get("choices") or []
            content = choices[0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(
                    part.get("text", "") for part in content if isinstance(part, dict)
                )
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise PlannerError(f"Malformed chat completion response envelope: {exc}") from exc

        raw_action = extract_json_object(str(content))
        planned = self._hydrate_action(raw_action, request)

        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

        logger.debug(
            "Planned %s (ref=%s) via %s/%s in %.1fms (%d tokens)",
            planned.action.value,
            planned.target_ref,
            self.provider,
            self.model,
            latency_ms,
            total_tokens,
        )

        return PlanResult(
            action=planned,
            tokens_used=total_tokens,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            model=self.model,
            used_vision=request.vision_frame is not None,
        )

    @staticmethod
    def _hydrate_action(raw: dict[str, Any], request: PlanRequest) -> PlannedAction:
        """Validate LLM JSON into PlannedAction and ground target_rect from UIA ref."""
        action_raw = str(raw.get("action") or "wait").strip().lower()
        try:
            action_type = ActionType(action_raw)
        except ValueError as exc:
            raise PlannerError(f"Unsupported action returned by planner: '{action_raw}'") from exc

        target_ref = raw.get("target_ref")
        if target_ref is not None:
            target_ref = str(target_ref).strip() or None

        target_rect: Rect | None = None
        target_label = str(raw.get("target_label") or "").strip()

        matched_el = request.state.find_by_ref(target_ref)
        if matched_el is not None:
            target_rect = matched_el.rect
            if not target_label:
                target_label = matched_el.name or matched_el.role
        elif isinstance(raw.get("target_rect"), dict):
            target_rect = Rect.model_validate(raw["target_rect"])
        elif isinstance(raw.get("target_rect"), list) and len(raw["target_rect"]) == 4:
            left, top, right, bottom = (int(v) for v in raw["target_rect"])
            target_rect = Rect(left=left, top=top, right=right, bottom=bottom)

        keys = raw.get("keys")
        if not isinstance(keys, list):
            keys = []
        app_args = raw.get("app_args")
        if not isinstance(app_args, list):
            app_args = []

        return PlannedAction(
            action=action_type,
            target_ref=target_ref,
            target_rect=target_rect,
            target_label=target_label[:200],
            text=str(raw["text"]) if raw.get("text") is not None else None,
            keys=[str(k) for k in keys],
            scroll_delta=int(raw.get("scroll_delta") or 0),
            app_name=str(raw["app_name"]) if raw.get("app_name") is not None else None,
            app_args=[str(a) for a in app_args],
            window_title=str(raw["window_title"]) if raw.get("window_title") is not None else None,
            wait_ms=int(raw.get("wait_ms") or 300),
            instruction=str(raw.get("instruction") or "")[:320],
            thought=str(raw.get("thought") or "")[:600],
            source="mock" if request.state.process_name == "mock" else "llm",
            confidence=max(0.0, min(1.0, float(raw.get("confidence", 0.85)))),
        )
