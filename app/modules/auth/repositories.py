from sqlalchemy import func, select

from app.core.repository import BaseRepository
from app.modules.auth.models import Role, User


class UserRepository(BaseRepository):
    async def get_by_id(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(func.lower(User.email) == email.lower()))
        return result.scalar_one_or_none()

    async def create(self, *, email: str, full_name: str, hashed_password: str, role: Role) -> User:
        user = User(email=email.lower(), full_name=full_name, hashed_password=hashed_password, role=role)
        self.session.add(user)
        await self.session.flush()
        return user
