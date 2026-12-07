from sqlalchemy.pool import NullPool

from app.core.config import Settings, to_asyncpg_url
from app.core.database import build_engine_options

BASE = {"jwt_secret_key": "x" * 40}


def make(**overrides) -> Settings:
    return Settings(_env_file=None, **{**BASE, **overrides})


def test_supabase_connection_strings_get_the_asyncpg_driver():
    assert to_asyncpg_url("postgresql://u:p@h:5432/postgres") == "postgresql+asyncpg://u:p@h:5432/postgres"
    assert to_asyncpg_url("postgres://u:p@h:6543/postgres") == "postgresql+asyncpg://u:p@h:6543/postgres"
    assert to_asyncpg_url("postgresql+asyncpg://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"

    s = make(
        database_url="postgres://postgres.abcd:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?ssl=require",
        migration_database_url="postgresql://postgres.abcd:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
    )
    assert s.database_url.startswith("postgresql+asyncpg://postgres.abcd:pw@")
    assert s.database_url.endswith("?ssl=require")
    assert s.migration_database_url.startswith("postgresql+asyncpg://")
    assert make(database_url="postgresql://u@h/db").migration_database_url is None


def test_session_mode_uses_a_small_pool():
    url, opts = build_engine_options(make(database_url="postgresql://u:p@h/db", db_pool_size=3, db_max_overflow=2))
    assert url == "postgresql+asyncpg://u:p@h/db"
    assert opts == {"pool_pre_ping": True, "pool_size": 3, "max_overflow": 2}


def test_transaction_pooler_disables_prepared_statements_and_pool():
    url, opts = build_engine_options(
        make(database_url="postgres://u.ref:p%40ss@h:6543/postgres?ssl=require", db_transaction_pooler=True)
    )
    assert "prepared_statement_cache_size=0" in url and "ssl=require" in url
    assert "p%40ss" in url  # an encoded password survives untouched
    assert opts["poolclass"] is NullPool
    args = opts["connect_args"]
    assert args["statement_cache_size"] == 0
    first, second = args["prepared_statement_name_func"](), args["prepared_statement_name_func"]()
    assert first != second  # every statement gets a unique name, so pooled backends never collide
