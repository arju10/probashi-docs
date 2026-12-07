from fastapi import APIRouter, Depends, Query, Response, status

from app.modules.auth.dependencies import require_admin, require_any_user
from app.modules.workers.dependencies import get_worker_service
from app.modules.workers.models import Stage
from app.modules.workers.schemas import WorkerCreate, WorkerList, WorkerRead, WorkerUpdate
from app.modules.workers.services import WorkerService

router = APIRouter(prefix="/workers", tags=["workers"])


@router.post("", response_model=WorkerRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
async def create_worker(data: WorkerCreate, service: WorkerService = Depends(get_worker_service)):
    return await service.create(data)


@router.get("", response_model=WorkerList, dependencies=[Depends(require_any_user)])
async def list_workers(
    q: str | None = Query(None, description="Search name, passport number or phone"),
    country: str | None = Query(None, description="Destination country"),
    stage: Stage | None = None,
    district: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    service: WorkerService = Depends(get_worker_service),
):
    return await service.list(q=q, country=country, stage=stage, district=district, limit=limit, offset=offset)


@router.get("/{worker_id}", response_model=WorkerRead, dependencies=[Depends(require_any_user)])
async def get_worker(worker_id: int, service: WorkerService = Depends(get_worker_service)):
    return await service.get(worker_id)


@router.patch("/{worker_id}", response_model=WorkerRead, dependencies=[Depends(require_admin)])
async def update_worker(worker_id: int, data: WorkerUpdate, service: WorkerService = Depends(get_worker_service)):
    return await service.update(worker_id, data)


@router.delete("/{worker_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)])
async def delete_worker(worker_id: int, service: WorkerService = Depends(get_worker_service)):
    await service.delete(worker_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
