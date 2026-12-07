from app.core.exceptions import ConflictError, NotFoundError
from app.modules.documents.models import DEFAULT_CHECKLIST_ORDER
from app.modules.documents.repositories import DocumentRepository
from app.modules.workers.models import Stage, Worker
from app.modules.workers.repositories import WorkerRepository
from app.modules.workers.schemas import WorkerCreate, WorkerList, WorkerUpdate


class WorkerService:
    def __init__(self, workers: WorkerRepository, documents: DocumentRepository) -> None:
        self.workers = workers
        self.documents = documents

    async def create(self, data: WorkerCreate) -> Worker:
        if await self.workers.get_by_passport(data.passport_no):
            raise ConflictError("A worker with this passport number already exists.")
        worker = await self.workers.create(**{**data.model_dump(), "passport_no": data.passport_no.upper()})
        # Every new worker starts with the standard document checklist, all "missing".
        await self.documents.create_many(worker.id, DEFAULT_CHECKLIST_ORDER)
        await self.workers.commit()
        return worker

    async def get(self, worker_id: int) -> Worker:
        worker = await self.workers.get(worker_id)
        if not worker:
            raise NotFoundError("Worker not found.")
        return worker

    async def list(
        self,
        *,
        q: str | None,
        country: str | None,
        stage: Stage | None,
        district: str | None,
        limit: int,
        offset: int,
    ) -> WorkerList:
        items, total = await self.workers.list(
            q=q, country=country, stage=stage, district=district, limit=limit, offset=offset
        )
        return WorkerList(items=items, total=total, limit=limit, offset=offset)

    async def update(self, worker_id: int, data: WorkerUpdate) -> Worker:
        worker = await self.get(worker_id)
        changes = data.model_dump(exclude_unset=True)
        new_passport = changes.get("passport_no")
        if new_passport:
            new_passport = new_passport.upper()
            changes["passport_no"] = new_passport
            existing = await self.workers.get_by_passport(new_passport)
            if existing and existing.id != worker.id:
                raise ConflictError("A worker with this passport number already exists.")
        for field, value in changes.items():
            setattr(worker, field, value)
        await self.workers.commit()
        await self.workers.session.refresh(worker)
        return worker

    async def delete(self, worker_id: int) -> None:
        worker = await self.get(worker_id)
        await self.workers.delete(worker)
        await self.workers.commit()
