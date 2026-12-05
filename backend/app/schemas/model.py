from pydantic import BaseModel


class ModelOut(BaseModel):
    id: int
    name: str
    provider: str           # tên provider, ví dụ "gemini"


class SettingsUpdate(BaseModel):
    model_id: int


class SettingsOut(BaseModel):
    conversation_id: int
    model_id: int