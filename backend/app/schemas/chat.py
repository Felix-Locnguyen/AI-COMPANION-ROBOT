from typing import Literal

from pydantic import BaseModel

class ChatRequest(BaseModel):
    conversation_id: int | None = None   # null thì tạo phiên mới
    message: str
    input_source: Literal["voice", "text"] = "text"   # nguồn gõ/nói (AI Cube Pha 1)

    def clean_message(self) -> str:
        """Bỏ khoảng trắng thừa, kiểm tra rỗng và độ dài (gọi sau khi validate)."""
        text = self.message.strip()
        if not text:
            raise ValueError("message không được rỗng")
        if len(text) > 2000:
            raise ValueError("message tối đa 2000 ký tự")
        return text


class SourceOut(BaseModel):
    """Nguồn web cho UI hiển thị link (AI Cube Pha 2)."""
    title: str
    url: str


class ChatResponse(BaseModel):
    conversation_id: int
    message_id: int
    reply: str
    postExpression: str     # API dùng postExpression, database dùng post_expression
    source: str             # 'ai' | 'fallback'
    sources: list[SourceOut] = []      # link nguồn từ web_search (nếu có)
    openUrl: str | None = None         # nút "Mở" — UI KHÔNG tự động mở (§2)