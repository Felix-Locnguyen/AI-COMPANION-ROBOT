from sqlalchemy import select

from app.core.config import get_settings
from app.models import AiModel, AiProvider
from app.services.providers import factory


def _force_thieu_key_env(monkeypatch):
    """Các test này giả định provider THIẾU key — không phụ thuộc .env cục bộ
    (máy dev có thể đã điền GEMINI_API_KEY/OPENAI_API_KEY thật)."""
    from app.services import key_service
    settings = get_settings().model_copy(
        update={"gemini_api_key": None, "openai_api_key": None}
    )
    monkeypatch.setattr(factory, "get_settings", lambda: settings)
    monkeypatch.setattr(key_service, "get_settings", lambda: settings)


def _chat(client, message, conversation_id=None):
    return client.post("/api/chat",
                       json={"conversation_id": conversation_id, "message": message})


def test_list_models_loai_provider_thieu_key(client, monkeypatch):
    _force_thieu_key_env(monkeypatch)
    res = client.get("/api/models")
    assert res.status_code == 200
    models = res.json()
    names = {(m["provider"], m["name"]) for m in models}

    # .env: GEMINI/OPENAI key rỗng, 6 hãng khác chưa có key DB → loại; ollama giữ
    assert ("gemini", "gemini-3.5-flash") not in names
    assert ("openai", "gpt-4o-mini") not in names
    assert ("anthropic", "claude-sonnet-5-5") not in names
    assert ("ollama", "qwen3:8b") in names
    # Mọi model trả về đều thuộc provider đã cấu hình
    assert all(factory.is_configured(m["provider"]) for m in models)


def test_doi_model_thanh_cong(client, fake_ai):
    conv = _chat(client, "hi").json()["conversation_id"]
    target = next(m for m in client.get("/api/models").json()
                  if m["provider"] == "ollama")

    res = client.patch(f"/api/conversations/{conv}/settings",
                       json={"model_id": target["id"]})
    assert res.status_code == 200
    assert res.json() == {"conversation_id": conv, "model_id": target["id"]}

    # Chat lần sau phải dùng model vừa chọn
    _chat(client, "lại hỏi", conversation_id=conv)
    assert fake_ai.calls[-1]["model"] == "qwen3:8b"


def test_doi_model_khong_ton_tai_400(client, fake_ai):
    conv = _chat(client, "hi").json()["conversation_id"]
    res = client.patch(f"/api/conversations/{conv}/settings",
                       json={"model_id": 999999})
    assert res.status_code == 400


def test_doi_model_inactive_400(client, fake_ai, db):
    conv = _chat(client, "hi").json()["conversation_id"]
    model = db.scalar(select(AiModel).join(AiProvider)
                      .where(AiProvider.name == "ollama"))
    model.is_active = False
    db.commit()

    res = client.patch(f"/api/conversations/{conv}/settings",
                       json={"model_id": model.id})
    assert res.status_code == 400


def test_doi_model_provider_thieu_key_400(client, fake_ai, db, monkeypatch):
    """Quyết định đã duyệt: model provider thiếu key → 400, không nhận rồi để fallback."""
    _force_thieu_key_env(monkeypatch)
    conv = _chat(client, "hi").json()["conversation_id"]
    gemini = db.scalar(select(AiModel).join(AiProvider)
                       .where(AiProvider.name == "gemini"))

    res = client.patch(f"/api/conversations/{conv}/settings",
                       json={"model_id": gemini.id})
    assert res.status_code == 400


def test_settings_phien_khong_ton_tai_404(client, fake_ai):
    res = client.patch("/api/conversations/999999/settings",
                       json={"model_id": 1})
    assert res.status_code == 404
