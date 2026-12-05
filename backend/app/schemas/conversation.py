from datetime import datetime
from pydantic import BaseModel, ConfigDict



class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None
    created_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    post_expression: str | None
    source: str | None
    created_at: datetime