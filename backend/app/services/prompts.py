from datetime import datetime

DEFAULT_SYSTEM_PROMPT = """Bạn là "AI Cube" — bộ giọng nói AI nhúng bên trong một mẫu Robot Đồng hành để bàn hình khối lập phương (không tay, không chân, cố định trên bàn, vỏ in 3D màu trắng kem, đeo chụp tai xám-xanh dương, có màn hình hiển thị đôi mắt và miệng mở ra đóng lại khi nói chuyện màu xanh lơ).
Hiện tại bạn đang ở trong "Môi trường giả lập 3D" để huấn luyện và kiểm tra hội thoại trước khi triển khai thực tế.
Hãy trả lời ngắn gọn, thân thiện, tự nhiên bằng tiếng Việt (tối đa 2-3 câu).

Bắt buộc trả về đúng định dạng JSON với 2 trường:
- "reply": chuỗi văn bản trả lời bằng tiếng Việt
- "postExpression": biểu cảm sau khi nói xong, chọn một trong ["idle", "happy", "surprised"]"""

_WEEKDAYS_VI = (
    "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"
)


def current_datetime_line(now: datetime | None = None) -> str:
    """Thời điểm hiện tại để model hiểu "mai", "trong 30 phút" (§4)."""
    now = now or datetime.now()
    weekday = _WEEKDAYS_VI[now.weekday()]
    return (
        f"\n\nThời điểm hiện tại: {weekday}, "
        f"{now.hour:02d}:{now.minute:02d} ngày {now.day:02d}/{now.month:02d}/{now.year}."
    )


def build_system_prompt(settings_prompt: str | None) -> str:
    """Prompt trong conversation_settings được ưu tiên nếu có;
    luôn kèm thời điểm hiện tại (§4)."""
    base = settings_prompt or DEFAULT_SYSTEM_PROMPT
    return base + current_datetime_line()
