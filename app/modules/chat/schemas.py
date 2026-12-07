from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    """Multi-turn: send the whole conversation so far; the last message must be from the user."""

    messages: list[ChatMessage] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def last_message_from_user(self):
        if self.messages[-1].role != "user":
            raise ValueError("The last message must have role 'user'.")
        return self


class ToolUsed(BaseModel):
    name: str
    arguments: dict


class ChatResponse(BaseModel):
    reply: str
    tools_used: list[ToolUsed]
