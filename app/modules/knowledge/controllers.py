from fastapi import APIRouter, Depends, Query

from app.modules.auth.dependencies import require_any_user
from app.modules.knowledge.dependencies import get_knowledge_service
from app.modules.knowledge.schemas import KnowledgeSearchResult
from app.modules.knowledge.services import KnowledgeService

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.get("/search", response_model=KnowledgeSearchResult, dependencies=[Depends(require_any_user)])
async def search_knowledge(
    q: str = Query(..., min_length=3, max_length=300),
    service: KnowledgeService = Depends(get_knowledge_service),
):
    """Semantic search over the knowledge base (the same search the chat agent uses)."""
    return await service.search(q)
