from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.modules.documents.repositories import DocumentRepository
from app.modules.documents.services import DocumentService
from app.modules.workers.repositories import WorkerRepository


def get_document_service(session: AsyncSession = Depends(get_session)) -> DocumentService:
    return DocumentService(DocumentRepository(session), WorkerRepository(session))
