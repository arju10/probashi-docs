"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-11-18 06:36:42.755638
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy


revision: str = '0001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # pgvector must exist before a VECTOR column can be created (the docker image ships it).
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table('knowledge_chunks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('source', sa.String(length=200), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('chunk_index', sa.Integer(), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=384), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_knowledge_chunks'))
    )
    op.create_index(op.f('ix_knowledge_chunks_source'), 'knowledge_chunks', ['source'], unique=False)
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding ON knowledge_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=False),
    sa.Column('hashed_password', sa.String(length=255), nullable=False),
    sa.Column('role', sa.Enum('admin', 'staff', name='role'), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users'))
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_table('workers',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=False),
    sa.Column('passport_no', sa.String(length=20), nullable=False),
    sa.Column('phone', sa.String(length=20), nullable=False),
    sa.Column('district', sa.String(length=60), nullable=False),
    sa.Column('destination_country', sa.String(length=60), nullable=False),
    sa.Column('job_title', sa.String(length=80), nullable=False),
    sa.Column('stage', sa.Enum('registered', 'documents', 'medical', 'training', 'bmet', 'visa', 'flight', 'deployed', name='stage'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_workers')),
    sa.UniqueConstraint('passport_no', name=op.f('uq_workers_passport_no'))
    )
    op.create_index(op.f('ix_workers_destination_country'), 'workers', ['destination_country'], unique=False)
    op.create_index(op.f('ix_workers_district'), 'workers', ['district'], unique=False)
    op.create_index(op.f('ix_workers_full_name'), 'workers', ['full_name'], unique=False)
    op.create_index(op.f('ix_workers_stage'), 'workers', ['stage'], unique=False)
    op.create_table('worker_documents',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('worker_id', sa.Integer(), nullable=False),
    sa.Column('doc_type', sa.Enum('passport', 'medical', 'police_clearance', 'training_cert', 'bmet_card', 'visa', 'flight_ticket', name='doc_type'), nullable=False),
    sa.Column('status', sa.Enum('missing', 'submitted', 'verified', 'rejected', name='doc_status'), nullable=False),
    sa.Column('expiry_date', sa.Date(), nullable=True),
    sa.Column('notes', sa.String(length=500), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['worker_id'], ['workers.id'], name=op.f('fk_worker_documents_worker_id_workers'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_worker_documents')),
    sa.UniqueConstraint('worker_id', 'doc_type', name='uq_worker_documents_worker_doc')
    )
    op.create_index(op.f('ix_worker_documents_expiry_date'), 'worker_documents', ['expiry_date'], unique=False)
    op.create_index(op.f('ix_worker_documents_worker_id'), 'worker_documents', ['worker_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_worker_documents_worker_id'), table_name='worker_documents')
    op.drop_index(op.f('ix_worker_documents_expiry_date'), table_name='worker_documents')
    op.drop_table('worker_documents')
    op.drop_index(op.f('ix_workers_stage'), table_name='workers')
    op.drop_index(op.f('ix_workers_full_name'), table_name='workers')
    op.drop_index(op.f('ix_workers_district'), table_name='workers')
    op.drop_index(op.f('ix_workers_destination_country'), table_name='workers')
    op.drop_table('workers')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunks_embedding")
    op.drop_index(op.f('ix_knowledge_chunks_source'), table_name='knowledge_chunks')
    op.drop_table('knowledge_chunks')
    # Postgres enum types are not dropped with their tables.
    for enum_name in ('doc_status', 'doc_type', 'stage', 'role'):
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")
