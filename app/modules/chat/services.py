import json
import logging

from app.agent.tools import TOOLS, ToolContext, run_tool
from app.core.config import get_settings
from app.integrations.llm import LLMClient, Message, ToolResult
from app.modules.chat.prompts import build_system_prompt
from app.modules.chat.schemas import ChatRequest, ChatResponse, ToolUsed

logger = logging.getLogger("app.chat")


class ChatService:
    def __init__(self, llm: LLMClient, tool_context: ToolContext) -> None:
        self.llm = llm
        self.ctx = tool_context

    async def reply(self, request: ChatRequest) -> ChatResponse:
        settings = get_settings()
        history = request.messages[-settings.chat_max_history_messages :]
        # Never start the model's context with an assistant turn.
        while history and history[0].role != "user":
            history = history[1:]
        messages = [Message(role=m.role, text=m.content) for m in history]

        system = build_system_prompt()
        tool_defs = [t.definition() for t in TOOLS.values()]
        tools_used: list[ToolUsed] = []

        for _ in range(settings.chat_max_tool_rounds):
            response = await self.llm.complete(system=system, messages=messages, tools=tool_defs)
            if not response.tool_calls:
                return ChatResponse(reply=response.text.strip() or "…", tools_used=tools_used)

            # The model decided to call tools: record its turn, run the tools, send results back.
            messages.append(Message(role="assistant", text=response.text, tool_calls=response.tool_calls))
            results: list[ToolResult] = []
            for call in response.tool_calls:
                tools_used.append(ToolUsed(name=call.name, arguments=call.arguments))
                try:
                    output = await run_tool(call.name, call.arguments, self.ctx)
                    results.append(ToolResult(call_id=call.id, content=json.dumps(output, default=str)))
                except Exception:
                    logger.exception("Tool %s failed", call.name)
                    await self.ctx.session.rollback()
                    results.append(
                        ToolResult(call_id=call.id, content='{"error": "The tool failed."}', is_error=True)
                    )
            messages.append(Message(role="user", tool_results=results))

        # Safety valve: too many tool rounds. Ask for a final answer with no tools.
        final = await self.llm.complete(system=system, messages=messages, tools=None)
        return ChatResponse(reply=final.text.strip() or "…", tools_used=tools_used)
