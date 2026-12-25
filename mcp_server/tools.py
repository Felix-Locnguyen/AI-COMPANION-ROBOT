"""Tools MCP — `mika_control` (GĐ3) + `memory_save/list/delete` (GĐ4).

Giữ nguyên error JSON của Curb `{ok, status, note|reason, ...}` để model
tự giải thích lỗi thay vì nổ chat (T3.5).
"""
import json
import logging
import os
import time
from functools import wraps

from mcp.server.mcpserver import MCPServer

from memory_extractor import extract_memories
from memory_store import KINDS, MemoryStoreError, add_memory, delete_memory, \
    list_memories, resolve_user_id
from mika_client import MikaError, get_client, poll_seconds, wait_deadline_s

logger = logging.getLogger("mcp.mika")


def _logged(tool: str):
    """T5.3 — log mỗi lần tool chạy: tên + args + status + duration_ms (stdout)."""
    def deco(fn):
        @wraps(fn)
        async def wrapper(*args, **kwargs):
            t0 = time.perf_counter()
            out = await fn(*args, **kwargs)
            ms = int((time.perf_counter() - t0) * 1000)
            brief = repr(kwargs) if kwargs else repr(args)
            status = ""
            try:
                parsed = json.loads(out)
                status = f" status={parsed.get('status', parsed.get('count', '?'))}"
            except (ValueError, TypeError, AttributeError):
                pass
            logger.info("tool %s%s %s (%dms)", tool, status, brief[:160], ms)
            return out
        return wrapper
    return deco

# streamable-http — xiaozhi container nối qua host.docker.internal:8020/mcp
mcp = MCPServer("mika-control")

MIKA_CONTROL_DESCRIPTION = (
    "Điều khiển điện thoại Android của người dùng (chạy nền, không chiếm màn hình): "
    "mở app, đọc thông tin trên máy (phiên bản, cài đặt…), thao tác theo yêu cầu. "
    "Dùng KHI NGƯỜI DÙNG YÊU CẦU việc trên ĐIỆN THOẠI (mở app, kiểm tra gì đó trên máy). "
    "KHÔNG dùng cho hỏi đáp thông thường — nếu chỉ cần trả lời kiến thức thì trả lời thẳng. "
    "Tool chờ Mika làm xong rồi trả JSON {ok, status, reply, turns}. "
    "Hãy TÓM TẮT NGẮN GỌN, rõ ràng bằng tiếng Việt dựa trên reply/turns cho người dùng; "
    "KHÔNG đọc nguyên văn JSON hay ký hiệu Markdown."
)


@mcp.tool(description=MIKA_CONTROL_DESCRIPTION)
@_logged("mika_control")
async def mika_control(goal: str) -> str:
    """Chạy một tác vụ trên điện thoại Android qua Mika. Xem description."""
    if not (goal or "").strip():
        return json.dumps({
            "ok": False, "status": "error",
            "note": "goal không được rỗng — mô tả việc cần làm trên điện thoại.",
        }, ensure_ascii=False)

    client = get_client()
    if client is None:
        return json.dumps({
            "ok": False, "status": "error",
            "note": ("Điện thoại chưa kết nối — báo người dùng mở Mika, bật "
                     "Connect through Wi-Fi và cấu hình MIKA_BASE_URL/MIKA_TOKEN."),
        }, ensure_ascii=False)

    try:
        task = await client.run_task(goal.strip())
        task_id = str(task.get("task_id") or task.get("id"))
        data = await client.wait_until_done(
            task_id, deadline_s=wait_deadline_s(), poll_s=poll_seconds(),
        )
    except MikaError as e:
        return json.dumps({"ok": False, "status": "error", "note": str(e)},
                          ensure_ascii=False)

    status = str(data.get("status") or "")
    if status == "done":
        # GĐ8 P2: trả đầu ra hội thoại Mika gọn cho LLM tự tóm tắt
        reply = str(data.get("answer") or "").strip()
        conv_id = data.get("conversation")
        turns = []
        if conv_id:
            try:
                conv = await client.conversation(str(conv_id))
                # shortcut: chỉ giữ 5 turn cuối / outcome 1200 ký tự để đỡ token;
                # nâng nếu user cần xem lại toàn bộ lịch sử hội thoại Mika
                for t in (conv.get("turns") or [])[-5:]:
                    turns.append({
                        "user_text": str(t.get("user_text") or "")[:300],
                        "outcome": str(t.get("outcome") or "")[:1200],
                    })
            except MikaError:
                pass
        if not reply and turns:
            reply = turns[-1]["outcome"]
        return json.dumps({
            "ok": True, "status": "done", "task_id": task_id,
            "reply": reply or "Mika đã xong.", "turns": turns,
        }, ensure_ascii=False)
    return json.dumps({
        "ok": False, "status": status,
        "reason": data.get("reason") or data.get("error") or "chưa xong",
        "task_id": task_id,
    }, ensure_ascii=False)


# ---------- memory (GĐ4) ----------

MEMORY_SAVE_DESCRIPTION = (
    "Ghi nhớ vĩnh viễn về người dùng (bảng memories): sở thích, thói quen, "
    "thông tin cá nhân. Dùng KHI NGƯỜI DÙNG bày tỏ sở thích ('tôi thích trả "
    "lời ngắn') hoặc giới thiệu bản thân ('mình ở hà nội'). "
    "kind='auto' (mặc định) tự trích từ nguyên câu người dùng; hoặc chỉ định "
    "kind=fact|preference|procedure + nội dung đã tóm tắt. "
    "Thông tin nhạy cảm (mật khẩu, OTP, số thẻ, email) bị chặn tự động. "
    "Trả về JSON: {ok, status: saved|duplicate|blocked|invalid|error, note}."
)

MEMORY_LIST_DESCRIPTION = (
    "Đọc memory đã lưu về người dùng. BẮT BUỘC gọi TRƯỚC khi trả lời bất kỳ "
    "câu nào về sở thích/thói quen/thông tin cá nhân của người dùng — kể cả "
    "hỏi gián tiếp ('tôi thích gì nhỉ?', 'bạn có nhớ mình thích gì không?'). "
    "KHÔNG BAO GIỜ trả lời 'chưa lưu/chưa nhớ' nếu chưa gọi memory_list. "
    "Trả về JSON: {ok, count, memories: [{id, kind, content}]}."
)

MEMORY_DELETE_DESCRIPTION = (
    "Xóa một memory theo id (dùng khi người dùng bảo quên/bỏ ghi nhớ). "
    "Trả về JSON: {ok, status: deleted|not_found|error, note}."
)


def _err(e: MemoryStoreError) -> str:
    return json.dumps({"ok": False, "status": "error", "note": str(e)},
                      ensure_ascii=False)


@mcp.tool(description=MEMORY_SAVE_DESCRIPTION)
@_logged("memory_save")
async def memory_save(content: str, kind: str = "auto") -> str:
    """Lưu memory từ tin người dùng. Xem description."""
    content = (content or "").strip()
    if not content:
        return json.dumps({
            "ok": False, "status": "invalid",
            "note": "content không được rỗng.",
        }, ensure_ascii=False)
    try:
        user_id = resolve_user_id()
        if kind == "auto":
            items = extract_memories(content)
            if not items:
                return json.dumps({
                    "ok": False, "status": "invalid",
                    "note": ("Không trích được memory — thử lại với "
                             f"kind={'|'.join(KINDS)} + nội dung cụ thể."),
                }, ensure_ascii=False)
            results = [add_memory(user_id, i["kind"], i["content"])
                       for i in items]
        else:
            results = [add_memory(user_id, kind, content)]
    except MemoryStoreError as e:
        return _err(e)

    saved = [r for r in results if r["ok"]]
    if not saved:
        return json.dumps(results[0], ensure_ascii=False)
    out: dict = {"ok": True, "status": "saved", "count": len(saved),
                 "items": saved}
    failed = [r for r in results if not r["ok"]]
    if failed:
        out["note"] = (f"{len(failed)} mục không lưu được: "
                       + "; ".join(r.get("note", "") for r in failed))
    return json.dumps(out, ensure_ascii=False)


@mcp.tool(description=MEMORY_LIST_DESCRIPTION)
@_logged("memory_list")
async def memory_list(kind: str = "", limit: int = 20) -> str:
    """Liệt kê memory đã lưu. Xem description."""
    if kind and kind not in KINDS:
        return json.dumps({
            "ok": False, "status": "invalid",
            "note": f"kind phải là {'|'.join(KINDS)} hoặc rỗng.",
        }, ensure_ascii=False)
    try:
        user_id = resolve_user_id()
        mems = list_memories(user_id, kind=kind or None, limit=limit)
    except MemoryStoreError as e:
        return _err(e)
    return json.dumps({"ok": True, "count": len(mems), "memories": mems},
                      ensure_ascii=False)


@mcp.tool(description=MEMORY_DELETE_DESCRIPTION)
@_logged("memory_delete")
async def memory_delete(memory_id: int) -> str:
    """Xóa memory theo id. Xem description."""
    try:
        user_id = resolve_user_id()
        ok = delete_memory(user_id, memory_id)
    except MemoryStoreError as e:
        return _err(e)
    if ok:
        return json.dumps({"ok": True, "status": "deleted"}, ensure_ascii=False)
    return json.dumps({
        "ok": False, "status": "not_found",
        "note": "Không tìm thấy memory (hoặc đã xóa trước đó).",
    }, ensure_ascii=False)


def main() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=8020,
            streamable_http_path="/mcp")


if __name__ == "__main__":
    main()
