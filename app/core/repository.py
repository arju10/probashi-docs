from sqlalchemy.ext.asyncio import AsyncSession


class BaseRepository:
    """Holds the session. Repositories contain queries only, no business rules."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def commit(self) -> None:
        await self.session.commit()
