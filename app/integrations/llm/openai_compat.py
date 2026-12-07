"""Adapter for any OpenAI-compatible chat-completions API with tool calling.

Works with free providers such as Groq, Google Gemini (OpenAI-compatible endpoint), OpenRouter and a
local Ollama server: only LLM_BASE_URL, LLM_API_KEY and LLM_MODEL change. Uses httpx directly, so it
adds no dependency.
"""

import json
import logging

import httpx

from app.core.exceptions import ServiceUnavailableError
from app.integrations.llm.base import LLMResponse, Message, ToolCall, ToolDefinition

logger = logging.getLogger("app.llm")


def to_openai_messages(system: str, messages: list[Message]) -> list[dict]:
    """Convert provider-neutral messages into OpenAI chat messages."""
    out: list[dict] = [{"role": "system", "content": system}]
    for m in messages:
        if m.tool_results:
            # One "tool" message per result, then any plain text from the same turn.
            out.extend({"role": "tool", "tool_call_id": r.call_id, "content": r.content} for r in m.tool_results)
            if m.text:
                out.append({"role": "user", "content": m.text})
        elif m.tool_calls:
            out.append(
                {
                    "role": "assistant",
                    "content": m.text or None,
                    "tool_calls": [
                        {
                            "id": c.id,
                            "type": "function",
                            "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                        }
                        for c in m.tool_calls
                    ],
                }
            )
        else:
            out.append({"role": m.role, "content": m.text})
    return out


class OpenAICompatibleLLM:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        max_tokens: int,
        timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,  # tests inject a fake server here
    ) -> None:
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        self._model = model
        self._max_tokens = max_tokens
        self._timeout = timeout
        self._transport = transport

    async def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> LLMResponse:
        body: dict = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "messages": to_openai_messages(system, messages),
        }
        if tools:
            body["tools"] = [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
                for t in tools
            ]
            body["tool_choice"] = "auto"

        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.post(self._url, headers=self._headers, json=body)
        except httpx.HTTPError:
            logger.exception("LLM request failed")
            raise ServiceUnavailableError("The AI assistant is temporarily unavailable.") from None

        if response.status_code == 429:
            # Free tiers have small quotas: tell the user plainly instead of a generic failure.
            logger.warning("LLM provider rate limit reached")
            raise ServiceUnavailableError("The free AI quota is used up for now. Try again in a minute.")
        if response.status_code >= 400:
            # Log the provider's message (never the API key) but do not pass it to the client.
            logger.error("LLM provider error %s: %s", response.status_code, response.text[:500])
            raise ServiceUnavailableError("The AI assistant is temporarily unavailable.")

        try:
            choice = response.json()["choices"][0]
            message = choice["message"]
        except (ValueError, KeyError, IndexError, TypeError):
            logger.error("Unexpected LLM response: %s", response.text[:500])
            raise ServiceUnavailableError("The AI assistant is temporarily unavailable.") from None

        calls: list[ToolCall] = []
        for i, call in enumerate(message.get("tool_calls") or []):
            function = call.get("function") or {}
            try:
                arguments = json.loads(function.get("arguments") or "{}")
                if not isinstance(arguments, dict):
                    arguments = {}
            except json.JSONDecodeError:
                arguments = {}  # the tool will report missing arguments back to the model
            calls.append(ToolCall(id=call.get("id") or f"call_{i}", name=function.get("name", ""), arguments=arguments))
        return LLMResponse(text=message.get("content") or "", tool_calls=calls, stop_reason=choice.get("finish_reason"))
