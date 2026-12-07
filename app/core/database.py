from collections.abc import AsyncIterator
from uuid import uuid4

from sqlalchemy import MetaData
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def build_engine_options(settings: Settings) -> tuple[str, dict]:
    """Return (url, create_async_engine kwargs) for the configured database.

    Normal / session-mode connections use a small pool. A transaction-mode pooler (Supabase :6543)
    cannot keep prepared statements between queries, so asyncpg's and SQLAlchemy's statement caches
    are turned off, statement names are made unique, and the pool is disabled (the pooler pools).
    """
    if not settings.db_transaction_pooler:
        return settings.database_url, {
            "pool_pre_ping": True,
            "pool_size": settings.db_pool_size,
            "max_overflow": settings.db_max_overflow,
        }
    url = make_url(settings.database_url).update_query_dict({"prepared_statement_cache_size": "0"})
    return url.render_as_string(hide_password=False), {
        "poolclass": NullPool,
        "connect_args": {
            "statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
        },
    }


_settings = get_settings()
_url, _engine_options = build_engine_options(_settings)
engine = create_async_engine(_url, **_engine_options)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request."""
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
