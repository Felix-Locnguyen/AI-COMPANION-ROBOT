"""GĐ4.5 T4.5.5 — gateway /v1/chat/completions.

Mock upstream bằng httpx.MockTransport thay respx (repo không có respx).
"""
import json

import httpx
from sqlalchemy import select

from app.models import AiModel, AiProvider, User

TOKEN = "test-secret-token"


def _set_active(db, provider_name="ollama"):
    model = db.scalar(select(AiModel).join(AiProvider)
                      .where(AiProvider.name == provider_name, AiModel.is_active.is_(True)))
    user = db.scalar(select(User))
    user.active_model_id = model.id
    db.commit()
    return model


def _gw_settings(monkeypatch):
    from app.core.config import get_settings
    from app.api import gateway
    s = get_settings().model_copy(update={"xiaozhi_gateway_token": TOKEN})
    monkeypatch.setattr(gateway, "get_settings", lambda: s)


def _mock_upstream(monkeypatch, handler):
    """Thay gateway._client() bằng client có MockTransport."""
    from app.api import gateway
    transport = httpx.MockTransport(handler)

    def _factory():
        return httpx.AsyncClient(transport=transport,
                                 timeout=httpx.Timeout(30.0))

    monkeypatch.setattr(gateway, "_client", _factory)


def test_sai_token_403_openai_shape(client, monkeypatch):
    _gw_settings(monkeypatch)
    res = client.post("/v1/chat/completions",
                      headers={"Authorization": "Bearer wrong"},
                      json={"model": "x", "messages": []})
    assert res.status_code == 403
    err = res.json()["error"]
    assert err["code"] == "invalid_api_key"
    assert err["type"] == "invalid_request_error"


def test_thieu_token_header_403(client, monkeypatch):
    _gw_settings(monkeypatch)
    res = client.post("/v1/chat/completions", json={"messages": []})
    assert res.status_code == 403


def test_token_chua_set_fail_closed(client, monkeypatch):
    """XIAOZHI_GATEWAY_TOKEN rỗng → 403 kể cả request hợp lệ."""
    from app.core.config import get_settings
    from app.api import gateway
    s = get_settings().model_copy(update={"xiaozhi_gateway_token": ""})
    monkeypatch.setattr(gateway, "get_settings", lambda: s)
    res = client.post("/v1/chat/completions",
                      headers={"Authorization": "Bearer anything"},
                      json={"messages": []})
    assert res.status_code == 403


def test_resolve_va_forward_ollama(client, db, monkeypatch):
    """Active model wins: URL upstream, model name từ DB, field model trong request bị bỏ."""
    _gw_settings(monkeypatch)
    model = _set_active(db, "ollama")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={
            "id": "cmpl-1", "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "hi"},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
        })

    _mock_upstream(monkeypatch, handler)
    res = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"model": "gpt-bat-ky-phai-bi-bo-qua",
              "messages": [{"role": "user", "content": "xin chào"}]},
    )
    assert res.status_code == 200
    assert seen["url"].endswith("/v1/chat/completions")
    assert "localhost:11434" in seen["url"] or "127.0.0.1" in seen["url"]
    # model trong request bị thay bằng active model từ DB
    assert seen["body"]["model"] == model.name
    assert seen["body"]["model"] != "gpt-bat-ky-phai-bi-bo-qua"
    assert seen["body"]["messages"][0]["content"] == "xin chào"
    # ollama không cần key → không gửi Authorization upstream
    assert seen["auth"] is None
    # non-stream: JSON trả về nguyên trạng
    assert res.json()["usage"]["total_tokens"] == 5


def test_stream_relay_byte_for_byte(client, db, monkeypatch):
    _gw_settings(monkeypatch)
    _set_active(db, "ollama")
    sse = (b'data: {"id":"1","choices":[{"delta":{"content":"Xin"}}]}\n\n'
           b'data: [DONE]\n\n')

    class _SseStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield sse

        async def aclose(self):
            pass

    def handler(request: httpx.Request) -> httpx.Response:
        # content= sẽ bị pre-consume → aiter_raw ném StreamConsumed; phải dùng stream=
        return httpx.Response(200, stream=_SseStream(),
                              headers={"content-type": "text/event-stream"})

    _mock_upstream(monkeypatch, handler)
    res = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"model": "curb", "stream": True,
              "messages": [{"role": "user", "content": "hi"}]},
    )
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    assert res.content == sse


def test_upstream_429_boc_shape_openai(client, db, monkeypatch):
    _gw_settings(monkeypatch)
    _set_active(db, "ollama")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={
            "error": {"message": "Rate limit reached", "type": "rate_limit_error",
                      "code": "rate_limit_exceeded"},
        })

    _mock_upstream(monkeypatch, handler)
    res = client.post("/v1/chat/completions",
                      headers={"Authorization": f"Bearer {TOKEN}"},
                      json={"model": "curb", "messages": []})
    assert res.status_code == 429
    assert res.json()["error"]["type"] == "rate_limit_error"


def test_upstream_loi_plain_text_boc_openai(client, db, monkeypatch):
    _gw_settings(monkeypatch)
    _set_active(db, "ollama")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error upstream")

    _mock_upstream(monkeypatch, handler)
    res = client.post("/v1/chat/completions",
                      headers={"Authorization": f"Bearer {TOKEN}"},
                      json={"model": "curb", "messages": []})
    assert res.status_code == 500
    err = res.json()["error"]
    assert "Internal Server Error upstream" in err["message"]
    assert err["code"] == "upstream_500"


def test_chua_chon_active_model_400(client, monkeypatch):
    _gw_settings(monkeypatch)
    # seed: users.active_model_id = None
    res = client.post("/v1/chat/completions",
                      headers={"Authorization": f"Bearer {TOKEN}"},
                      json={"model": "curb", "messages": []})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "no_active_model"
