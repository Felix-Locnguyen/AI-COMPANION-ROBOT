from typing import Literal

from pydantic import BaseModel


class FeedbackIn(BaseModel):
    rating: Literal[-1, 1]
    corrected_reply: str | None = None
    note: str | None = None


class FeedbackOut(BaseModel):
    message_id: int
    rating: int | None
    corrected_reply: str | None
    note: str | None