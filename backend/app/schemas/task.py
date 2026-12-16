from datetime import datetime

from pydantic import BaseModel, Field


class TaskCreate(BaseModel):
    kind: str = Field(min_length=1, max_length=100)
    payload: dict | None = None
    idempotency_key: str | None = Field(default=None, max_length=200)


class TaskOut(BaseModel):
    id: int
    kind: str
    status: str
    attempts: int
    progress: int
    result: dict | None = None
    error: str | None = None
    idempotency_key: str | None = None
    created_at: datetime
    finished_at: datetime | None = None

    model_config = {"from_attributes": True}
