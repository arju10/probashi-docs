import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Stage(str, enum.Enum):
    REGISTERED = "registered"
    DOCUMENTS = "documents"
    MEDICAL = "medical"
    TRAINING = "training"
    BMET = "bmet"
    VISA = "visa"
    FLIGHT = "flight"
    DEPLOYED = "deployed"


def _enum_values(enum_cls):
    return [m.value for m in enum_cls]


class Worker(Base):
    __tablename__ = "workers"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), index=True)
    passport_no: Mapped[str] = mapped_column(String(20), unique=True)
    phone: Mapped[str] = mapped_column(String(20))
    district: Mapped[str] = mapped_column(String(60), index=True)
    destination_country: Mapped[str] = mapped_column(String(60), index=True)
    job_title: Mapped[str] = mapped_column(String(80))
    stage: Mapped[Stage] = mapped_column(
        Enum(Stage, name="stage", values_callable=_enum_values), default=Stage.REGISTERED, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    documents = relationship(
        "WorkerDocument", back_populates="worker", cascade="all, delete-orphan", passive_deletes=True
    )
