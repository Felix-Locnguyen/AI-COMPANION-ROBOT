"""GĐ4 T4.1 — memory: port backend/tests/test_memory.py sang mcp_server.

Giữ nguyên test extractor/sensitive/store; bỏ phần FastAPI/chat/prompt của Curb
(thay bằng test tool trực tiếp — T4.4 sẽ test E2E qua chat).
"""
import asyncio
import json

import memory_store
from memory_extractor import extract_memories
from memory_sensitive import is_sensitive
from tools import memory_delete, memory_list, memory_save


def run(coro) -> dict:
    return json.loads(asyncio.run(coro))


# ---------- rules extractor (G3) ----------

def test_extract_thich_thanh_preference():
    items = extract_memories("tôi thích trả lời ngắn gọn nhé")
    assert any(i["kind"] == "preference"
               and i["content"].startswith("trả lời ngắn gọn") for i in items)


def test_extract_khong_thich_va_fact():
    items = extract_memories("mình ghét nói dài dòng. tôi là sinh viên")
    kinds = {(i["kind"], i["content"]) for i in items}
    assert ("preference", "sinh viên") not in kinds            # "ghét" → preference
    assert any(k == "preference" for k, _ in kinds)
    assert ("fact", "sinh viên") in kinds


def test_extract_off_khong_trich(monkeypatch):
    monkeypatch.setenv("MEMORY_EXTRACTOR", "off")
    assert extract_memories("tôi thích trả lời ngắn") == []


def test_extract_khong_trich_tu_reply_cua_ai():
    # extractor chỉ nhận user_text — AI reply không truyền vào
    assert extract_memories("") == []


# ---------- SensitiveFilter ----------

def test_sensitive_chan_mat_khau_the_otp_email():
    assert is_sensitive("mật khẩu của tôi là hunter2") is not None
    assert is_sensitive("số thẻ 4111 1111 1111 1111") is not None
    assert is_sensitive("OTP 123456") is not None
    assert is_sensitive("mã xác nhận: 654321") is not None
    assert is_sensitive("email tôi là nguyen@example.com") is not None
    assert is_sensitive("tôi thích trả lời ngắn") is None      # bình thường → an toàn


# ---------- store: blocked + dedupe + CRUD ----------

def test_store_khong_luu_memory_nhay_cam(mem_env):
    out = memory_store.add_memory(mem_env, "fact", "mật khẩu wifi là abc123")
    assert out["ok"] is False and out["status"] == "blocked"
    assert memory_store.list_memories(mem_env) == []


def test_store_dedupe(mem_env):
    assert memory_store.add_memory(
        mem_env, "preference", "trả lời ngắn")["ok"] is True
    out = memory_store.add_memory(mem_env, "preference", "trả lời ngắn")
    assert out["ok"] is False and out["status"] == "duplicate"
    assert len(memory_store.list_memories(mem_env)) == 1


def test_store_delete(mem_env):
    row = memory_store.add_memory(mem_env, "fact", "mình ở hà nội")
    assert memory_store.delete_memory(mem_env, row["id"]) is True
    assert memory_store.delete_memory(mem_env, row["id"]) is False   # đã xóa
    assert memory_store.delete_memory(mem_env, 999999) is False


# ---------- tool trực tiếp (thay cho phần chat integration cũ) ----------

def test_memory_save_tool_luu_va_list(mem_env):
    out = run(memory_save("tôi thích trả lời ngắn gọn nhé"))
    assert out["ok"] is True and out["status"] == "saved"
    assert out["items"][0]["kind"] == "preference"

    mems = run(memory_list())
    assert mems["ok"] is True
    assert any("ngắn gọn" in m["content"] for m in mems["memories"])


def test_memory_save_tool_chan_mat_khau(mem_env):
    out = run(memory_save("mật khẩu của tôi là hunter2", kind="fact"))
    assert out["ok"] is False and out["status"] == "blocked"
    assert run(memory_list())["memories"] == []


def test_memory_save_tool_kind_sai(mem_env):
    out = run(memory_save("nhạc jazz", kind="music"))
    assert out["ok"] is False and out["status"] == "invalid"


def test_memory_delete_tool(mem_env):
    saved = run(memory_save("mình ở hà nội"))
    memory_id = saved["items"][0]["id"]
    assert run(memory_delete(memory_id))["ok"] is True
    assert run(memory_delete(memory_id))["status"] == "not_found"
