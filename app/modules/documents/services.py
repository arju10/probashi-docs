from datetime import date, timedelta

from app.core.exceptions import ConflictError, NotFoundError
from app.modules.documents.models import DEFAULT_CHECKLIST_ORDER, DocStatus, WorkerDocument
from app.modules.documents.repositories import DocumentRepository
from app.modules.documents.schemas import (
    ChecklistItem,
    ChecklistRead,
    DocumentCreate,
    DocumentUpdate,
    ExpiringDocument,
)
from app.modules.workers.repositories import WorkerRepository

EXPIRING_SOON_DAYS = 30
_ORDER = {t: i for i, t in enumerate(DEFAULT_CHECKLIST_ORDER)}


def _state(doc: WorkerDocument, today: date) -> tuple[str, int | None]:
    days_left = (doc.expiry_date - today).days if doc.expiry_date else None
    if doc.status == DocStatus.MISSING:
        return "missing", days_left
    if doc.status == DocStatus.REJECTED:
        return "rejected", days_left
    if days_left is not None and days_left < 0:
        return "expired", days_left
    if doc.status == DocStatus.SUBMITTED:
        return "pending_verification", days_left
    if days_left is not None and days_left <= EXPIRING_SOON_DAYS:
        return "expiring_soon", days_left
    return "ok", days_left


class DocumentService:
    def __init__(self, documents: DocumentRepository, workers: WorkerRepository) -> None:
        self.documents = documents
        self.workers = workers

    async def _require_worker(self, worker_id: int):
        worker = await self.workers.get(worker_id)
        if not worker:
            raise NotFoundError("Worker not found.")
        return worker

    async def list_for_worker(self, worker_id: int) -> list[WorkerDocument]:
        await self._require_worker(worker_id)
        return await self.documents.list_for_worker(worker_id)

    async def create(self, worker_id: int, data: DocumentCreate) -> WorkerDocument:
        await self._require_worker(worker_id)
        if await self.documents.get_by_worker_and_type(worker_id, data.doc_type):
            raise ConflictError("This worker already has that document type.")
        doc = await self.documents.create(worker_id=worker_id, **data.model_dump())
        await self.documents.commit()
        return doc

    async def update(self, document_id: int, data: DocumentUpdate) -> WorkerDocument:
        doc = await self.documents.get(document_id)
        if not doc:
            raise NotFoundError("Document not found.")
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(doc, field, value)
        await self.documents.commit()
        await self.documents.session.refresh(doc)
        return doc

    async def delete(self, document_id: int) -> None:
        doc = await self.documents.get(document_id)
        if not doc:
            raise NotFoundError("Document not found.")
        await self.documents.delete(doc)
        await self.documents.commit()

    async def expiring(self, days: int = EXPIRING_SOON_DAYS) -> list[ExpiringDocument]:
        today = date.today()
        rows = await self.documents.expiring_before(today + timedelta(days=days))
        return [
            ExpiringDocument(
                document_id=doc.id,
                worker_id=worker.id,
                worker_name=worker.full_name,
                destination_country=worker.destination_country,
                doc_type=doc.doc_type,
                status=doc.status,
                expiry_date=doc.expiry_date,
                days_left=(doc.expiry_date - today).days,
            )
            for doc, worker in rows
        ]

    async def checklist(self, worker_id: int) -> ChecklistRead:
        worker = await self._require_worker(worker_id)
        today = date.today()
        docs = sorted(await self.documents.list_for_worker(worker_id), key=lambda d: _ORDER[d.doc_type])
        items: list[ChecklistItem] = []
        for doc in docs:
            state, days_left = _state(doc, today)
            items.append(
                ChecklistItem(
                    document_id=doc.id,
                    doc_type=doc.doc_type,
                    status=doc.status,
                    expiry_date=doc.expiry_date,
                    state=state,
                    days_left=days_left,
                )
            )
        outstanding = [i for i in items if i.state != "ok"]
        blocking = [i for i in outstanding if i.state != "expiring_soon"]
        next_step = None
        if blocking:
            first = blocking[0]
            next_step = f"{first.doc_type.value.replace('_', ' ')}: {first.state.replace('_', ' ')}"
        return ChecklistRead(
            worker_id=worker.id,
            worker_name=worker.full_name,
            passport_no=worker.passport_no,
            destination_country=worker.destination_country,
            stage=worker.stage,
            items=items,
            outstanding=outstanding,
            verified_count=len([i for i in items if i.state in ("ok", "expiring_soon")]),
            total_count=len(items),
            complete=not blocking and bool(items),
            next_step=next_step,
        )
