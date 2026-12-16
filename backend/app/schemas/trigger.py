from datetime import datetime

from pydantic import BaseModel, Field


class TriggerCreate(BaseModel):
    kind: str = "schedule"                 # MVP: chỉ schedule
    name: str = Field(min_length=1, max_length=200)
    hour: int = Field(ge=0, le=23)
    minute: int = Field(ge=0, le=59)


class TriggerOut(BaseModel):
    id: int
    kind: str
    name: str
    spec: dict
    enabled: bool
    next_at: datetime
    last_run_at: datetime | None = None

    model_config = {"from_attributes": True}
