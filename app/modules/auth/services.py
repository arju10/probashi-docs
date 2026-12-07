from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.modules.auth.models import Role, User
from app.modules.auth.repositories import UserRepository
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse


class AuthService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    async def register(self, data: RegisterRequest) -> User:
        if await self.users.get_by_email(data.email):
            raise ConflictError("An account with this email already exists.")
        # Public sign-up always creates STAFF. Admins are created by seed/another admin only.
        user = await self.users.create(
            email=data.email,
            full_name=data.full_name,
            hashed_password=hash_password(data.password),
            role=Role.STAFF,
        )
        await self.users.commit()
        return user

    async def login(self, data: LoginRequest) -> TokenResponse:
        user = await self.users.get_by_email(data.email)
        # Same error + same work for "unknown email" and "wrong password".
        password_ok = verify_password(data.password, user.hashed_password if user else None)
        if not user or not password_ok or not user.is_active:
            raise UnauthorizedError("Incorrect email or password.")
        token, expires_in = create_access_token(user.id)
        return TokenResponse(access_token=token, expires_in=expires_in)

    async def get_user_for_token(self, user_id: int) -> User:
        """Load the user (and so the CURRENT role) from the database for each request."""
        user = await self.users.get_by_id(user_id)
        if not user or not user.is_active:
            raise UnauthorizedError("Invalid or expired token.")
        return user
