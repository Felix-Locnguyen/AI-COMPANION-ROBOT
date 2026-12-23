"""Pha 7 — API key mã hóa: encrypt roundtrip, CRUD + mask, 422/404, lỗi giải mã."""
from sqlalchemy import select

from app.core import crypto
from app.models import AiModel, AiProvider, UserApiKey


def test_encrypt_roundtrip():
    token = crypto.encrypt("sk-test-1234567890")
    assert isinstance(token, bytes)
    assert token != b"sk-test-1234567890"      # không lưu chữ thường
    assert crypto.decrypt(token) == "sk-test-1234567890"


def test_decrypt_token_sai():
    try:
        crypto.decrypt(b"not-a-fernet-token")
    except crypto.KeyCryptoError:
        pass
    else:
        raise AssertionError("phải ném KeyCryptoError khi token hỏng")


def test_list_providers(client, db):
    res = client.get("/api/providers")
    assert res.status_code == 200
    data = res.json()
    names = {p["name"] for p in data}
    assert {"openai", "anthropic", "gemini", "deepseek", "mimo", "groq", "xai"} <= names

    openai = next(p for p in data if p["name"] == "openai")
    assert openai["configured"] is False       # chưa có key
    assert openai["key_mask"] is None

    ollama = next(p for p in data if p["name"] == "ollama")
    assert ollama["configured"] is True        # có OLLAMA_BASE_URL, không cần key

    # is_default khớp DEFAULT_PROVIDER trong .env (không hardcode — máy khác
    # có thể đặt default khác; hiện là groq cho nhanh, ollama là fallback local)
    from app.core.config import get_settings
    defaults = [p["name"] for p in data if p["is_default"]]
    assert defaults == [get_settings().default_provider]


def test_luu_key_va_mask(client, db):
    res = client.put("/api/providers/openai/key",
                     json={"api_key": "sk-abcdefgh12345678"})
    assert res.status_code == 200
    body = res.json()
    assert body["configured"] is True
    assert body["key_mask"] == "••••5678"
    assert "sk-abcdefgh" not in str(body)      # không lộ key trong response

    # DB chỉ chứa bytes mã hóa + last4, không có chữ thường
    row = db.scalar(select(UserApiKey))
    assert isinstance(row.encrypted_key, bytes)
    assert b"sk-abcdefgh" not in row.encrypted_key
    assert row.key_last4 == "5678"

    # Danh sách vẫn mask
    listed = next(p for p in client.get("/api/providers").json()
                  if p["name"] == "openai")
    assert listed["key_mask"] == "••••5678"


def test_cap_nhat_key_upsert(client, db):
    client.put("/api/providers/openai/key", json={"api_key": "sk-first-key-0001"})
    client.put("/api/providers/openai/key", json={"api_key": "sk-second-key-0002"})
    rows = db.scalars(select(UserApiKey)).all()
    assert len(rows) == 1                      # upsert, không tạo row mới
    assert rows[0].key_last4 == "0002"
    assert crypto.decrypt(rows[0].encrypted_key) == "sk-second-key-0002"


def test_xoa_key(client, db):
    client.put("/api/providers/openai/key", json={"api_key": "sk-to-delete-0003"})
    assert client.delete("/api/providers/openai/key").status_code == 204
    assert db.scalar(select(UserApiKey)) is None
    assert client.delete("/api/providers/openai/key").status_code == 404  # không có để xóa


def test_key_sai_422(client):
    assert client.put("/api/providers/openai/key",
                      json={"api_key": ""}).status_code == 422
    assert client.put("/api/providers/openai/key",
                      json={"api_key": "   "}).status_code == 422
    assert client.put("/api/providers/openai/key",
                      json={"api_key": "abc"}).status_code == 422  # quá ngắn
    assert client.put("/api/providers/openai/key",
                      json={"api_key": "sk có khoảng trắng"}).status_code == 422


def test_provider_la_404(client):
    assert client.put("/api/providers/xyz/key",
                      json={"api_key": "sk-valid-key-123"}).status_code == 404
    assert client.delete("/api/providers/xyz/key").status_code == 404
