"""GĐ4 T4.1 — SensitiveFilter: chặn thông tin nhạy cảm khỏi memory
(port pattern từ Mika core/learn/memory/SensitiveFilter — regex, không network).
Chạy MỌI đường ghi memory — LLM không thể lách (xem memory_store.add_memory)."""
import re

# (mô tả, pattern) — khớp → KHÔNG lưu
_SENSITIVE: list[tuple[str, re.Pattern]] = [
    ("mật khẩu", re.compile(
        r"(?:mật khẩu|mat khau|password|passcode|pin)\s*[:=]?\s*\S+",
        re.IGNORECASE,
    )),
    ("OTP", re.compile(
        r"(?:otp|mã xác nhận|xác thực|verification code)\s*[:=]?\s*\d{4,8}",
        re.IGNORECASE,
    )),
    ("số thẻ", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
]


def is_sensitive(text: str) -> str | None:
    """Trả về lý do (str) nếu nhạy cảm; None nếu an toàn."""
    for reason, pattern in _SENSITIVE:
        if pattern.search(text or ""):
            return reason
    return None
