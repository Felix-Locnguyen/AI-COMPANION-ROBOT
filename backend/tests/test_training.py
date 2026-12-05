import json

from sqlalchemy import select

from app.models import Message, MessageFeedback
from app.services.providers.base import ProviderError


def _chat(client, message, conversation_id=None):
    return client.post("/api/chat",
                       json={"conversation_id": conversation_id, "message": message})


def _last_assistant_id(db):
    return db.scalars(
        select(Message.id).where(Message.role == "assistant").order_by(Message.id.desc())
    ).first()


def _export_lines(client):
    res = client.get("/api/training/export")
    assert res.status_code == 200
    return [json.loads(line) for line in res.text.splitlines() if line]


# ---------- POST /messages/{id}/feedback ----------

def test_tao_feedback(client, fake_ai, db):
    _chat(client, "xin chào")
    msg_id = _last_assistant_id(db)

    res = client.post(f"/api/messages/{msg_id}/feedback",
                      json={"rating": 1, "note": "tốt"})
    assert res.status_code == 200
    assert res.json() == {"message_id": msg_id, "rating": 1,
                          "corrected_reply": None, "note": "tốt"}

    feedback = db.scalar(
        select(MessageFeedback).where(MessageFeedback.message_id == msg_id)
    )
    assert feedback is not None
    assert feedback.rating == 1


def test_cap_nhat_feedback_upsert(client, fake_ai, db):
    _chat(client, "xin chào")
    msg_id = _last_assistant_id(db)

    client.post(f"/api/messages/{msg_id}/feedback", json={"rating": 1})
    res = client.post(f"/api/messages/{msg_id}/feedback",
                      json={"rating": -1, "corrected_reply": "đáp án sửa",
                            "note": "sai nghĩa"})
    assert res.status_code == 200
    assert res.json() == {"message_id": msg_id, "rating": -1,
                          "corrected_reply": "đáp án sửa", "note": "sai nghĩa"}

    # upsert theo unique (message_id, user_id) → vẫn chỉ 1 bản ghi
    feedbacks = db.scalars(
        select(MessageFeedback).where(MessageFeedback.message_id == msg_id)
    ).all()
    assert len(feedbacks) == 1
    assert feedbacks[0].rating == -1
    assert feedbacks[0].corrected_reply == "đáp án sửa"


def test_feedback_tin_user_404(client, fake_ai, db):
    _chat(client, "xin chào")
    user_msg_id = db.scalars(
        select(Message.id).where(Message.role == "user").order_by(Message.id.desc())
    ).first()

    res = client.post(f"/api/messages/{user_msg_id}/feedback", json={"rating": 1})
    assert res.status_code == 404


def test_feedback_tin_khong_ton_tai_404(client, fake_ai):
    res = client.post("/api/messages/999999/feedback", json={"rating": 1})
    assert res.status_code == 404


def test_feedback_rating_sai_422(client, fake_ai, db):
    _chat(client, "xin chào")
    msg_id = _last_assistant_id(db)

    assert client.post(f"/api/messages/{msg_id}/feedback",
                       json={"rating": 0}).status_code == 422
    assert client.post(f"/api/messages/{msg_id}/feedback",
                       json={"rating": 2}).status_code == 422


# ---------- GET /training/export ----------

def test_export_rong(client, fake_ai):
    res = client.get("/api/training/export")
    assert res.status_code == 200
    assert res.text == ""


def test_export_co_ban(client, fake_ai, db):
    _chat(client, "xin chào")

    lines = _export_lines(client)
    assert len(lines) == 1
    assert set(lines[0]) == {"message_id", "input", "output"}
    assert lines[0]["input"] == "xin chào"
    assert lines[0]["output"] == "Xin chào!"


def test_export_loc_dung(client, fake_ai, db):
    # Cặp 1: bình thường, rating 1 → giữ, output gốc
    _chat(client, "hỏi một")
    asst1 = _last_assistant_id(db)
    client.post(f"/api/messages/{asst1}/feedback", json={"rating": 1})

    # Cặp 2: AI lỗi → fallback → bỏ
    fake_ai.error = ProviderError("hỏng", retryable=False)
    _chat(client, "hỏi hai")
    fake_ai.error = None

    # Cặp 3: -1 chưa sửa → bỏ
    _chat(client, "hỏi ba")
    asst3 = _last_assistant_id(db)
    client.post(f"/api/messages/{asst3}/feedback", json={"rating": -1})

    # Cặp 4: -1 đã sửa → giữ, output = corrected_reply
    _chat(client, "hỏi bốn")
    asst4 = _last_assistant_id(db)
    client.post(f"/api/messages/{asst4}/feedback",
                json={"rating": -1, "corrected_reply": "bản sửa"})

    # Cặp 5: chưa đánh giá → giữ (đã chốt: xuất tất cả cặp AI)
    _chat(client, "hỏi năm")

    lines = _export_lines(client)
    assert [line["input"] for line in lines] == ["hỏi một", "hỏi bốn", "hỏi năm"]

    by_input = {line["input"]: line for line in lines}
    assert by_input["hỏi một"]["output"] == "Xin chào!"    # rating 1 → nội dung gốc
    assert by_input["hỏi bốn"]["output"] == "bản sửa"      # ưu tiên corrected_reply
    assert by_input["hỏi năm"]["output"] == "Xin chào!"    # chưa đánh giá → nội dung gốc
