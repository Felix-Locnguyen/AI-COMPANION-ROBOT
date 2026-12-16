"""WP-08 — memory: rules extractor · SensitiveFilter · store · prompt · API."""
from sqlalchemy import select

from app.core.config import get_settings
from app.db.seed import get_default_user
from app.models import Memory
from app.services import chat_service
from app.services.memory import extractor, store
from app.services.memory.sensitive import is_sensitive


# ---------- rules extractor (G3) ----------

def test_extract_thich_thanh_preference():
    items = extractor.extract_memories("tôi thích trả lời ngắn gọn nhé")
    assert any(i["kind"] == "preference"
               and i["content"].startswith("trả lời ngắn gọn") for i in items)


def test_extract_khong_thich_va_fact():
    items = extractor.extract_memories("mình ghét nói dài dòng. tôi là sinh viên")
    kinds = {(i["kind"], i["content"]) for i in items}
    assert ("preference", "sinh viên") not in kinds            # "ghét" → preference
    assert any(k == "preference" for k, _ in kinds)
    assert ("fact", "sinh viên") in kinds


def test_extract_off_khong_trich(monkeypatch):
    s = get_settings().model_copy(update={"memory_extractor": "off"})
    monkeypatch.setattr("app.services.memory.extractor.get_settings", lambda: s)
    assert extractor.extract_memories("tôi thích trả lời ngắn") == []


def test_extract_khong_trich_tu_reply_cua_ai():
    # extractor chỉ nhận user_text — AI reply không truyền vào (chat_service)
    assert extractor.extract_memories("") == []


# ---------- SensitiveFilter ----------

def test_sensitive_chan_mat_khau_the_otp_email():
    assert is_sensitive("mật khẩu của tôi là hunter2") is not None
    assert is_sensitive("số thẻ 4111 1111 1111 1111") is not None
    assert is_sensitive("OTP 123456") is not None
    assert is_sensitive("mã xác nhận: 654321") is not None
    assert is_sensitive("email tôi là nguyen@example.com") is not None
    assert is_sensitive("tôi thích trả lời ngắn") is None      # bình thường → an toàn


def test_store_khong_luu_memory_nhay_cam(db):
    user = get_default_user(db)
    assert store.add_memory(db, user.id, "fact",
                            "mật khẩu wifi là abc123") is None
    assert db.scalar(select(Memory)) is None


# ---------- store: dedupe + CRUD ----------

def test_store_dedupe(db):
    user = get_default_user(db)
    row = store.add_memory(db, user.id, "preference", "trả lời ngắn")
    assert row is not None
    assert store.add_memory(db, user.id, "preference", "trả lời ngắn") is None  # trùng
    assert len(store.list_memories(db, user.id)) == 1


def test_store_delete(db):
    user = get_default_user(db)
    row = store.add_memory(db, user.id, "fact", "mình ở hà nội")
    assert store.delete_memory(db, user.id, row.id) is True
    assert store.delete_memory(db, user.id, row.id) is False   # đã xóa → False
    assert store.delete_memory(db, user.id, 999999) is False


# ---------- tích hợp: chat lưu memory + prompt lượt sau ----------

def test_chat_luu_memory_va_nhet_vao_prompt_tiep_theo(client, fake_ai, db):
    # lượt 1: người dùng bày tỏ sở thích
    res = client.post("/api/chat", json={"message": "tôi thích trả lời ngắn gọn"})
    assert res.status_code == 200

    user = get_default_user(db)
    mems = store.list_memories(db, user.id)
    assert any(m.kind == "preference" and "ngắn gọn" in m.content for m in mems)

    # lượt 2: system prompt phải chứa memory đó
    client.post("/api/chat", json={"message": "hỏi cái khác"})
    assert len(fake_ai.calls) >= 2
    assert "ngắn gọn" in fake_ai.calls[-1]["system_prompt"]
    assert "Thông tin ghi nhớ" in fake_ai.calls[-1]["system_prompt"]


def test_extract_loi_khong_pha_hoi_luot_chat(client, fake_ai, monkeypatch):
    def _boom(text):
        raise RuntimeError("extractor nổ")

    monkeypatch.setattr(chat_service.memory_extractor, "extract_memories", _boom)
    res = client.post("/api/chat", json={"message": "tôi thích test lỗi"})
    assert res.status_code == 200                  # best-effort — lượt chat vẫn chạy
    assert res.json()["source"] == "ai"


# ---------- API ----------

def test_api_list_va_delete_memory(client, fake_ai, db):
    client.post("/api/chat", json={"message": "tôi thích cà phê sữa đá"})
    res = client.get("/api/memory")
    assert res.status_code == 200
    rows = res.json()
    target = next(r for r in rows if "cà phê" in r["content"])
    assert target["kind"] == "preference"

    assert client.delete(f"/api/memory/{target['id']}").status_code == 204
    assert client.delete(f"/api/memory/{target['id']}").status_code == 404
    ids = [r["id"] for r in client.get("/api/memory").json()]
    assert target["id"] not in ids


def test_api_filter_theo_kind(client, fake_ai):
    client.post("/api/chat", json={"message": "tôi thích nhạc jazz"})
    prefs = client.get("/api/memory?kind=preference").json()
    assert all(r["kind"] == "preference" for r in prefs)
    assert any("jazz" in r["content"] for r in prefs)
