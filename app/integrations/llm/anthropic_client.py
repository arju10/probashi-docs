import logging

import anthropic

from app.core.exceptions import ServiceUnavailableError
from app.integrations.llm.base import LLMResponse, Message, ToolCall, ToolDefinition

logger = logging.getLogger("app.llm")


def _to_api_messages(messages: list[Message]) -> list[dict]:
    api_messages: list[dict] = []
    for m in messages:
        if m.tool_results:
            content: list[dict] = [
                {
                    "type": "tool_result",
                    "tool_use_id": r.call_id,
                    "content": r.content,
                    **({"is_error": True} if r.is_error else {}),
                }
                for r in m.tool_results
            ]
            if m.text:
                content.append({"type": "text", "text": m.text})
        elif m.tool_calls:
            content = []
            if m.text:
                content.append({"type": "text", "text": m.text})
            content.extend(
                {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments} for c in m.tool_calls
            )
        else:
            content = m.text
        api_messages.append({"role": m.role, "content": content})
    return api_messages


class AnthropicLLM:
    def __init__(self, api_key: str, model: str, max_tokens: int) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self._model = model
        self._max_tokens = max_tokens

    async def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> LLMResponse:
        kwargs: dict = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "system": system,
            "messages": _to_api_messages(messages),
        }
        if tools:
            kwargs["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools
            ]
        try:
            response = await self._client.messages.create(**kwargs)
        except anthropic.APIError:
            logger.exception("LLM provider call failed")
            raise ServiceUnavailableError("The AI assistant is temporarily unavailable.") from None

        text = "".join(block.text for block in response.content if block.type == "text")
        calls = [
            ToolCall(id=block.id, name=block.name, arguments=dict(block.input))
            for block in response.content
            if block.type == "tool_use"
        ]
        return LLMResponse(text=text, tool_calls=calls, stop_reason=response.stop_reason)
