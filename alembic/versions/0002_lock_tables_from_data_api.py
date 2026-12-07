"""lock tables from the Supabase Data API

Supabase can expose tables in the public schema through its auto-generated REST API (PostgREST),
reachable with the project's public anon key. This app talks to the database ONLY through the
FastAPI backend (as the table owner), so the API roles must have no access at all:

* ENABLE ROW LEVEL SECURITY with no policies = the anon / authenticated roles see zero rows.
  The backend connects as the table owner, and owners bypass RLS (Postgres does not apply it to
  the owner unless FORCE ROW LEVEL SECURITY is set, which we do not do).
* REVOKE removes their table and sequence privileges as well (only when those roles exist, so this
  migration is a harmless no-op beyond RLS on plain Postgres / the local docker database).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-21
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ["users", "workers", "worker_documents", "knowledge_chunks", "alembic_version"]
TABLES_WITH_ID_SEQUENCE = ["users", "workers", "worker_documents", "knowledge_chunks"]  # alembic_version has none


def upgrade() -> None:
    for table in TABLES:
        op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')

    tables_sql = ", ".join(f"'{t}'" for t in TABLES)
    id_tables_sql = ", ".join(f"'{t}'" for t in TABLES_WITH_ID_SEQUENCE)
    op.execute(
        f"""
        DO $$
        DECLARE
            role_name text;
            table_name text;
            seq text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    FOREACH table_name IN ARRAY ARRAY[{tables_sql}] LOOP
                        EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', table_name, role_name);
                    END LOOP;
                    FOREACH table_name IN ARRAY ARRAY[{id_tables_sql}] LOOP
                        seq := pg_get_serial_sequence(format('public.%I', table_name), 'id');
                        IF seq IS NOT NULL THEN
                            EXECUTE format('REVOKE ALL ON SEQUENCE %s FROM %I', seq, role_name);
                        END IF;
                    END LOOP;
                END IF;
            END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    # Privileges that were revoked from anon/authenticated are intentionally NOT restored.
    for table in TABLES:
        op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')
