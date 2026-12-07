from fastapi import APIRouter, Depends, Query, Response, status

from app.modules.auth.dependencies import require_admin, require_any_user
from app.modules.documents.schemas import (
    ChecklistRead,
    DocumentCreate,
    DocumentRead,
    DocumentUpdate,
    ExpiringDocument,
)
from app.modules.documents.dependencies import get_document_service
from app.modules.documents.services import DocumentService

router = APIRouter(tags=["documents"])


@router.get("/documents/expiring", response_model=list[ExpiringDocument], dependencies=[Depends(require_any_user)])
async def expiring_documents(
    days: int = Query(30, ge=0, le=365, description="Include documents expiring within this many days"),
    service: DocumentService = Depends(get_document_service),
):
    return await service.expiring(days)


@router.get("/workers/{worker_id}/documents", response_model=list[DocumentRead], dependencies=[Depends(require_any_user)])
async def list_worker_documents(worker_id: int, service: DocumentService = Depends(get_document_service)):
    return await service.list_for_worker(worker_id)


@router.get("/workers/{worker_id}/checklist", response_model=ChecklistRead, dependencies=[Depends(require_any_user)])
async def worker_checklist(worker_id: int, service: DocumentService = Depends(get_document_service)):
    return await service.checklist(worker_id)


@router.post(
    "/workers/{worker_id}/documents",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def add_worker_document(
    worker_id: int, data: DocumentCreate, service: DocumentService = Depends(get_document_service)
):
    return await service.create(worker_id, data)


@router.patch("/documents/{document_id}", response_model=DocumentRead, dependencies=[Depends(require_any_user)])
async def update_document(
    document_id: int, data: DocumentUpdate, service: DocumentService = Depends(get_document_service)
):
    """Admins and staff can update status / expiry (day-to-day office work)."""
    return await service.update(document_id, data)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)])
async def delete_document(document_id: int, service: DocumentService = Depends(get_document_service)):
    await service.delete(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
