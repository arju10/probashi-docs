import enum
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Enum, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class DocType(str, enum.Enum):
    PASSPORT = "passport"
    MEDICAL = "medical"
    POLICE_CLEARANCE = "police_clearance"
    TRAINING_CERT = "training_cert"
    BMET_CARD = "bmet_card"
    VISA = "visa"
    FLIGHT_TICKET = "flight_ticket"


# Order in which a worker normally completes them (used for "next step" hints).
DEFAULT_CHECKLIST_ORDER = list(DocType)


class DocStatus(str, enum.Enum):
    MISSING = "missing"
    SUBMITTED = "submitted"
    VERIFIED = "verified"
    REJECTED = "rejected"


def _enum_values(enum_cls):
    return [m.value for m in enum_cls]


class WorkerDocument(Base):
    __tablename__ = "worker_documents"
    __table_args__ = (UniqueConstraint("worker_id", "doc_type", name="uq_worker_documents_worker_doc"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    worker_id: Mapped[int] = mapped_column(ForeignKey("workers.id", ondelete="CASCADE"), index=True)
    doc_type: Mapped[DocType] = mapped_column(Enum(DocType, name="doc_type", values_callable=_enum_values))
    status: Mapped[DocStatus] = mapped_column(
        Enum(DocStatus, name="doc_status", values_callable=_enum_values), default=DocStatus.MISSING
    )
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    worker = relationship("Worker", back_populates="documents")
