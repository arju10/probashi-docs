from datetime import date

from sqlalchemy import func, select

from app.core.repository import BaseRepository
from app.modules.documents.models import DocStatus, DocType, WorkerDocument
from app.modules.workers.models import Worker


class DocumentRepository(BaseRepository):
    async def get(self, document_id: int) -> WorkerDocument | None:
        return await self.session.get(WorkerDocument, document_id)

    async def list_for_worker(self, worker_id: int) -> list[WorkerDocument]:
        result = await self.session.execute(
            select(WorkerDocument).where(WorkerDocument.worker_id == worker_id).order_by(WorkerDocument.id)
        )
        return list(result.scalars())

    async def get_by_worker_and_type(self, worker_id: int, doc_type: DocType) -> WorkerDocument | None:
        result = await self.session.execute(
            select(WorkerDocument).where(
                WorkerDocument.worker_id == worker_id, WorkerDocument.doc_type == doc_type
            )
        )
        return result.scalar_one_or_none()

    async def create(self, **fields) -> WorkerDocument:
        doc = WorkerDocument(**fields)
        self.session.add(doc)
        await self.session.flush()
        return doc

    async def create_many(self, worker_id: int, doc_types: list[DocType]) -> None:
        self.session.add_all(
            WorkerDocument(worker_id=worker_id, doc_type=t, status=DocStatus.MISSING) for t in doc_types
        )
        await self.session.flush()

    async def delete(self, doc: WorkerDocument) -> None:
        await self.session.delete(doc)
        await self.session.flush()

    async def expiring_before(self, cutoff: date, limit: int = 200) -> list[tuple[WorkerDocument, Worker]]:
        """Documents with an expiry date on/before the cutoff (already expired ones included)."""
        result = await self.session.execute(
            select(WorkerDocument, Worker)
            .join(Worker, Worker.id == WorkerDocument.worker_id)
            .where(WorkerDocument.expiry_date.is_not(None), WorkerDocument.expiry_date <= cutoff)
            .where(WorkerDocument.status != DocStatus.MISSING)
            .order_by(WorkerDocument.expiry_date, Worker.full_name)
            .limit(limit)
        )
        return [(doc, worker) for doc, worker in result.all()]

    async def count_by_status(self) -> dict[str, int]:
        result = await self.session.execute(
            select(WorkerDocument.status, func.count()).group_by(WorkerDocument.status)
        )
        return {status.value: count for status, count in result.all()}

    async def count_expiring(self, cutoff: date) -> int:
        return (
            await self.session.scalar(
                select(func.count())
                .select_from(WorkerDocument)
                .where(WorkerDocument.expiry_date.is_not(None), WorkerDocument.expiry_date <= cutoff)
                .where(WorkerDocument.status != DocStatus.MISSING)
            )
        ) or 0
