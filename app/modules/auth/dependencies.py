from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.core.exceptions import ForbiddenError
from app.core.security import decode_access_token
from app.modules.auth.models import Role, User
from app.modules.auth.repositories import UserRepository
from app.modules.auth.services import AuthService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{get_settings().api_v1_prefix}/auth/token")


def get_auth_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    return AuthService(UserRepository(session))


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    auth: AuthService = Depends(get_auth_service),
) -> User:
    return await auth.get_user_for_token(decode_access_token(token))


def require_roles(*roles: Role):
    """Dependency factory: 403 unless the user's role (from the DB) is allowed."""

    async def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise ForbiddenError("Your role cannot perform this action.")
        return user

    return checker


require_admin = require_roles(Role.ADMIN)
require_any_user = require_roles(Role.ADMIN, Role.STAFF)
