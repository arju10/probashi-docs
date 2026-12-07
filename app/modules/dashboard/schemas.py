from pydantic import BaseModel


class DashboardSummary(BaseModel):
    total_workers: int
    workers_by_stage: dict[str, int]
    documents_by_status: dict[str, int]
    expiring_in_30_days: int  # includes already-expired documents
