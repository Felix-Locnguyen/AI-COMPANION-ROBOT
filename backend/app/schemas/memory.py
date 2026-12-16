from datetime import datetime

from pydantic import BaseModel


class MemoryOut(BaseModel):
    id: int
    kind: str
    content: str
    source: str
    created_at: datetime

    model_config = {"from_attributes": True}
