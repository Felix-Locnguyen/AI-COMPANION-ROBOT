from sqlalchemy import select

from app.models import Conversation, Message


def _chat(client, message, conversation_id=None):
    return client.post("/api/chat",
                       json={"conversation_id": conversation_id, "message": message})


def test_list_moi_nhat_truoc(client, fake_ai):
    ids = [_chat(client, f"câu {i}").json()["conversation_id"] for i in range(3)]
    res = client.get("/api/conversations")
    assert res.status_code == 200
    data = res.json()
    assert [c["id"] for c in data] == list(reversed(ids))   # mới nhất trước
    assert set(data[0]) == {"id", "title", "created_at"}
    assert data[0]["title"] is None


def test_list_loai_da_xoa(client, fake_ai, db):
    first = _chat(client, "một").json()["conversation_id"]
    _chat(client, "hai")
    assert client.delete(f"/api/conversations/{first}").status_code == 204

    listed = [c["id"] for c in client.get("/api/conversations").json()]
    assert first not in listed
    assert len(listed) == 1


def test_messages_dung_thu_tu(client, fake_ai):
    conv = _chat(client, "xin chào").json()["conversation_id"]
    _chat(client, "tiếp", conversation_id=conv)

    res = client.get(f"/api/conversations/{conv}/messages")
    assert res.status_code == 200
    assert [(m["role"], m["content"]) for m in res.json()] == [
        ("user", "xin chào"),
        ("assistant", "Xin chào!"),
        ("user", "tiếp"),
        ("assistant", "Xin chào!"),
    ]


def test_messages_phien_khong_ton_tai_404(client, fake_ai):
    assert client.get("/api/conversations/999999/messages").status_code == 404


def test_xoam_mem_giu_du_lieu(client, fake_ai, db):
    conv = _chat(client, "xin chào").json()["conversation_id"]
    assert client.delete(f"/api/conversations/{conv}").status_code == 204

    # Xóa rồi thì 404 cả DELETE lần 2 lẫn GET messages
    assert client.delete(f"/api/conversations/{conv}").status_code == 404
    assert client.get(f"/api/conversations/{conv}/messages").status_code == 404

    # Nhưng dữ liệu vẫn còn trong DB (xóa mềm)
    conversation = db.scalar(select(Conversation).where(Conversation.id == conv))
    db.refresh(conversation)
    assert conversation.deleted_at is not None
    assert db.scalars(
        select(Message).where(Message.conversation_id == conv)
    ).all() != []
