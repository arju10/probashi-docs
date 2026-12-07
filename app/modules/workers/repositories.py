from sqlalchemy import func, or_, select

from app.core.repository import BaseRepository
from app.modules.workers.models import Stage, Worker


class WorkerRepository(BaseRepository):
    async def get(self, worker_id: int) -> Worker | None:
        return await self.session.get(Worker, worker_id)

    async def get_by_passport(self, passport_no: str) -> Worker | None:
        result = await self.session.execute(
            select(Worker).where(func.upper(Worker.passport_no) == passport_no.upper())
        )
        return result.scalar_one_or_none()

    async def find_by_name(self, name: str, limit: int = 5) -> list[Worker]:
        result = await self.session.execute(
            select(Worker).where(Worker.full_name.ilike(f"%{name}%")).order_by(Worker.full_name).limit(limit)
        )
        return list(result.scalars())

    def _filtered(self, q: str | None, country: str | None, stage: Stage | None, district: str | None):
        stmt = select(Worker)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(
                or_(Worker.full_name.ilike(like), Worker.passport_no.ilike(like), Worker.phone.ilike(like))
            )
        if country:
            stmt = stmt.where(Worker.destination_country.ilike(country))
        if stage:
            stmt = stmt.where(Worker.stage == stage)
        if district:
            stmt = stmt.where(Worker.district.ilike(district))
        return stmt

    async def list(
        self,
        *,
        q: str | None = None,
        country: str | None = None,
        stage: Stage | None = None,
        district: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Worker], int]:
        base = self._filtered(q, country, stage, district)
        total = await self.session.scalar(select(func.count()).select_from(base.subquery()))
        result = await self.session.execute(base.order_by(Worker.created_at.desc(), Worker.id.desc()).limit(limit).offset(offset))
        return list(result.scalars()), total or 0

    async def count_by_stage(self) -> dict[str, int]:
        result = await self.session.execute(select(Worker.stage, func.count()).group_by(Worker.stage))
        return {stage.value: count for stage, count in result.all()}

    async def create(self, **fields) -> Worker:
        worker = Worker(**fields)
        self.session.add(worker)
        await self.session.flush()
        return worker

    async def delete(self, worker: Worker) -> None:
        await self.session.delete(worker)
        await self.session.flush()
