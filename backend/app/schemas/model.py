from pydantic import BaseModel


class ModelOut(BaseModel):
    id: int
    name: str
    provider: str           # tên provider, ví dụ "gemini"


class SettingsUpdate(BaseModel):
    model_id: int


class SettingsOut(BaseModel):
    conversation_id: int | str   # web bridge gửi hex — chỉ tương thích URL
    model_id: int