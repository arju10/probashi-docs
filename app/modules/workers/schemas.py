from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.workers.models import Stage


class WorkerBase(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    passport_no: str = Field(min_length=6, max_length=20, pattern=r"^[A-Za-z0-9]+$")
    phone: str = Field(min_length=7, max_length=20, pattern=r"^\+?[0-9\- ]+$")
    district: str = Field(min_length=2, max_length=60)
    destination_country: str = Field(min_length=2, max_length=60)
    job_title: str = Field(min_length=2, max_length=80)


class WorkerCreate(WorkerBase):
    pass


class WorkerUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    passport_no: str | None = Field(default=None, min_length=6, max_length=20, pattern=r"^[A-Za-z0-9]+$")
    phone: str | None = Field(default=None, min_length=7, max_length=20, pattern=r"^\+?[0-9\- ]+$")
    district: str | None = Field(default=None, min_length=2, max_length=60)
    destination_country: str | None = Field(default=None, min_length=2, max_length=60)
    job_title: str | None = Field(default=None, min_length=2, max_length=80)
    stage: Stage | None = None


class WorkerRead(WorkerBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stage: Stage
    created_at: datetime


class WorkerList(BaseModel):
    items: list[WorkerRead]
    total: int
    limit: int
    offset: int
