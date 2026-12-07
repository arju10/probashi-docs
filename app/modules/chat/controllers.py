from fastapi import APIRouter, Depends

from app.modules.auth.dependencies import require_any_user
from app.modules.chat.dependencies import get_chat_service
from app.modules.chat.schemas import ChatRequest, ChatResponse
from app.modules.chat.services import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse, dependencies=[Depends(require_any_user)])
async def chat(request: ChatRequest, service: ChatService = Depends(get_chat_service)):
    """Multi-turn chat with the agent. It can call database tools and search the knowledge base."""
    return await service.reply(request)
