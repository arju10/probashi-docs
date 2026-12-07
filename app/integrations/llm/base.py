"""Provider-neutral types for the LLM integration layer.

The rest of the app (chat service, tools) only knows these types. Swapping the model
provider means writing one new adapter that implements `LLMClient`.
"""

from dataclasses import dataclass, field
from typing import Literal, Protocol


@dataclass
class ToolDefinition:
    name: str
    description: str
    input_schema: dict


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class ToolResult:
    call_id: str
    content: str
    is_error: bool = False


@dataclass
class Message:
    role: Literal["user", "assistant"]
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)  # assistant asked for tools
    tool_results: list[ToolResult] = field(default_factory=list)  # user turn carrying tool output


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall]
    stop_reason: str | None = None


class LLMClient(Protocol):
    async def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> LLMResponse: ...
