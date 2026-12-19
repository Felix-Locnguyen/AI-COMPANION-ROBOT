"""WP-07 — tool `phone_control`: model tự quyết định khi nào cần điều khiển
điện thoại (tool-choice = bộ phân loại intent — thay cho nhánh intent riêng).

Chỉ đăng ký khi mika_enabled + có MIKA_BASE_URL/MIMA_TOKEN (ẩn như Mika ẩn tool).
"""
import logging

from app.core.config import get_settings
from app.services.mika.client import MikaError, get_client
from app.services.tools import ToolError, ToolSpec

logger = logging.getLogger("app.mika")

PHONE_CONTROL_SPEC = ToolSpec(
    name="phone_control",
    description=(
        "Điều khiển điện thoại Android của người dùng (chạy nền, không chiếm màn hình): "
        "mở app, đọc thông tin trên máy (phiên bản, cài đặt…), thao tác theo yêu cầu. "
        "Dùng KHI NGƯỜI DÙNG YÊU CẦU việc trên ĐIỆN THOẠI (mở app, kiểm tra gì đó trên máy). "
        "KHÔNG dùng cho hỏi đáp thông thường — nếu chỉ cần trả lời kiến thức thì trả lời thẳng. "
        "Trả về JSON: {ok, status, result|note}."
    ),
    parameters={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["control", "wake", "state"],
                "description": "control = chạy tác vụ thường; wake = chỉ bật màn hình; state = kiểm tra trạng thái màn hình và khóa.",
            },
            "goal": {
                "type": "string",
                "description": "Việc cần làm trên điện thoại, nói tự nhiên (vd 'mở Cài đặt, đọc phiên bản Android'). Bắt buộc khi action=control.",
            },
        },
        "required": [],
    },
)


async def phone_control(args: dict) -> dict:
    client = get_client()
    if client is None:
        return {
            "ok": False, "status": "error",
            "note": ("Điện thoại chưa kết nối — báo người dùng mở Mika, bật "
                     "Connect through Wi-Fi và cấu hình MIKA_BASE_URL/MIKA_TOKEN."),
        }
    action = (args.get("action") or "control").strip().lower()
    if action not in {"control", "wake", "state"}:
        raise ToolError("action phải là control, wake hoặc state")

    try:
        if action == "wake":
            return {"ok": True, "status": "done", "result": await client.wake_device()}
        if action == "state":
            return {"ok": True, "status": "done", "result": await client.device_state()}
    except MikaError as e:
        return {"ok": False, "status": "error", "note": str(e)}

    goal = (args.get("goal") or "").strip()
    if not goal:
        raise ToolError("goal không được rỗng")

    s = get_settings()
    try:
        task = await client.run_task(goal)
        task_id = str(task.get("task_id") or task.get("id"))
        data = await client.wait_until_done(
            task_id, deadline_s=s.mika_tool_wait_s, poll_s=s.mika_poll_seconds,
        )
    except MikaError as e:
        # không nổ chat — trả status cho model giải thích
        return {"ok": False, "status": "error", "note": str(e)}

    status = str(data.get("status") or "")
    if status == "done":
        return {"ok": True, "status": "done", "result": data}
    return {
        "ok": False, "status": status,
        "reason": data.get("reason") or data.get("error") or "chưa xong",
        "task_id": task_id,
    }
