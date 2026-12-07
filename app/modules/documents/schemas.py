from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.documents.models import DocStatus, DocType
from app.modules.workers.models import Stage


class DocumentCreate(BaseModel):
    doc_type: DocType
    status: DocStatus = DocStatus.MISSING
    expiry_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class DocumentUpdate(BaseModel):
    status: DocStatus | None = None
    expiry_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    worker_id: int
    doc_type: DocType
    status: DocStatus
    expiry_date: date | None
    notes: str | None
    updated_at: datetime


class ExpiringDocument(BaseModel):
    document_id: int
    worker_id: int
    worker_name: str
    destination_country: str
    doc_type: DocType
    status: DocStatus
    expiry_date: date
    days_left: int  # negative = already expired


class ChecklistItem(BaseModel):
    document_id: int
    doc_type: DocType
    status: DocStatus
    expiry_date: date | None
    state: str  # ok | expiring_soon | expired | missing | pending_verification | rejected
    days_left: int | None = None


class ChecklistRead(BaseModel):
    worker_id: int
    worker_name: str
    passport_no: str
    destination_country: str
    stage: Stage
    items: list[ChecklistItem]
    outstanding: list[ChecklistItem]
    verified_count: int
    total_count: int
    complete: bool
    next_step: str | None
