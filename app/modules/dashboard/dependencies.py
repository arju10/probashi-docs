from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.modules.dashboard.services import DashboardService
from app.modules.documents.repositories import DocumentRepository
from app.modules.workers.repositories import WorkerRepository


def get_dashboard_service(session: AsyncSession = Depends(get_session)) -> DashboardService:
    return DashboardService(WorkerRepository(session), DocumentRepository(session))
