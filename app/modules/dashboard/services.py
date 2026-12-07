from datetime import date, timedelta

from app.modules.dashboard.schemas import DashboardSummary
from app.modules.documents.repositories import DocumentRepository
from app.modules.workers.models import Stage
from app.modules.workers.repositories import WorkerRepository


class DashboardService:
    def __init__(self, workers: WorkerRepository, documents: DocumentRepository) -> None:
        self.workers = workers
        self.documents = documents

    async def summary(self) -> DashboardSummary:
        by_stage = await self.workers.count_by_stage()
        # Always include every stage so charts/pipelines have stable keys.
        ordered = {s.value: by_stage.get(s.value, 0) for s in Stage}
        return DashboardSummary(
            total_workers=sum(ordered.values()),
            workers_by_stage=ordered,
            documents_by_status=await self.documents.count_by_status(),
            expiring_in_30_days=await self.documents.count_expiring(date.today() + timedelta(days=30)),
        )
