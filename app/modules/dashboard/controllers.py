from fastapi import APIRouter, Depends

from app.modules.auth.dependencies import require_any_user
from app.modules.dashboard.dependencies import get_dashboard_service
from app.modules.dashboard.schemas import DashboardSummary
from app.modules.dashboard.services import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary, dependencies=[Depends(require_any_user)])
async def dashboard_summary(service: DashboardService = Depends(get_dashboard_service)):
    return await service.summary()
