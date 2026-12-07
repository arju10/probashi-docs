from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.modules.documents.repositories import DocumentRepository
from app.modules.workers.repositories import WorkerRepository
from app.modules.workers.services import WorkerService


def get_worker_service(session: AsyncSession = Depends(get_session)) -> WorkerService:
    return WorkerService(WorkerRepository(session), DocumentRepository(session))
