from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.tools import ToolContext
from app.core.database import get_session
from app.integrations.embeddings import EmbeddingClient, get_embedding_client
from app.integrations.llm import LLMClient, get_llm_client
from app.modules.chat.services import ChatService


def get_chat_service(
    session: AsyncSession = Depends(get_session),
    embeddings: EmbeddingClient = Depends(get_embedding_client),
    llm: LLMClient = Depends(get_llm_client),
) -> ChatService:
    return ChatService(llm, ToolContext(session=session, embeddings=embeddings))
