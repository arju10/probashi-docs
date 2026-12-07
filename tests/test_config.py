import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_app_refuses_to_start_without_required_secrets(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    missing = {e["loc"][0] for e in exc.value.errors()}
    assert {"database_url", "jwt_secret_key"} <= missing


def test_short_jwt_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://x@localhost/x")
    monkeypatch.setenv("JWT_SECRET_KEY", "too-short")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
