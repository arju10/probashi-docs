from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.modules.auth.dependencies import get_auth_service, get_current_user
from app.modules.auth.models import User
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse, UserRead
from app.modules.auth.services import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterRequest, service: AuthService = Depends(get_auth_service)):
    return await service.register(data)


@router.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest, service: AuthService = Depends(get_auth_service)):
    return await service.login(data)


@router.post("/token", response_model=TokenResponse, include_in_schema=True, summary="Login (form) for Swagger 'Authorize'")
async def login_form(
    form: OAuth2PasswordRequestForm = Depends(),
    service: AuthService = Depends(get_auth_service),
):
    """Same as /auth/login but takes a form body so the Swagger Authorize button works."""
    return await service.login(LoginRequest(email=form.username, password=form.password))


@router.get("/me", response_model=UserRead)
async def me(user: User = Depends(get_current_user)):
    return user
