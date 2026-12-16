from datetime import datetime

from pydantic import BaseModel


class RunEventOut(BaseModel):
    seq: int
    kind: str
    payload: dict | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
