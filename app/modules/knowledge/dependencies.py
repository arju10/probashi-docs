from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.integrations.embeddings import EmbeddingClient, get_embedding_client
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.services import KnowledgeService


def get_knowledge_service(
    session: AsyncSession = Depends(get_session),
    embeddings: EmbeddingClient = Depends(get_embedding_client),
) -> KnowledgeService:
    return KnowledgeService(KnowledgeRepository(session), embeddings)
