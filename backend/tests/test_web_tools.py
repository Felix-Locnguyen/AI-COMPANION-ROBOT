"""AI Cube Pha 2 — web tools: SearXNG mocked (kết quả / down), SSRF guard,
đăng ký tool vào chat + sources/openUrl về UI. Không gọi mạng thật ở đây."""
import json

import pytest

from app.services.providers.base import AIProvider, AIResult, ProviderError, parse_ai_reply
from app.services.tools import ToolExecutor, ToolValidationError
from app.services.tools.web import (
    FETCH_PAGE_SPEC,
    WEB_SEARCH_SPEC,
    WebToolError,
    fetch_page,
    validate_public_url,
    web_search,
)
from app.services.tools import web as web_module

SEARCH_JSON = {
    "results": [
        {"title": "Tin thời tiết", "url": "https://example.com/weather", "content": "Hà Nội 30°C"},
        {"title": "Bản đồ", "url": "https://example.com/map", "content": "Bản đồ VN"},
        {"title": "Thừa", "url": "https://example.com/extra", "content": "x" * 500},
    ]
}


class _FakeResponse:
    def __init__(self, status_code=200, json_data=None, text="", content_type="text/html"):
        self.status_code = status_code
        self._json = json_data
        self.text = text
        self.headers = {"content-type": content_type}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        if self._json is None:
            raise ValueError("not json")
        return self._json


@pytest.fixture()
def patch_client(monkeypatch):
    """Thay httpx.AsyncClient trong module web bằng fake (monkeypatch tự hoàn)."""
    def _patch(response=None, exc=None):
        captured = {}

        class FakeAsyncClient:
            def __init__(self, **kwargs):
                captured.update(kwargs)

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def get(self, url, headers=None):
                captured["url"] = url
                if exc:
                    raise exc
                return response

        monkeypatch.setattr(web_module.httpx, "AsyncClient", FakeAsyncClient)
        return captured

    return _patch


# ---------- web_search ----------

@pytest.mark.asyncio
async def test_web_search_ket_qua(patch_client):
    patch_client(response=_FakeResponse(json_data=SEARCH_JSON))
    out = await web_search({"query": "thời tiết Hà Nội", "max_results": 5})
    assert out["ok"] is True
    assert len(out["results"]) == 3
    r = out["results"][0]
    assert r["title"] == "Tin thời tiết"
    assert r["url"] == "https://example.com/weather"
    assert r["snippet"].startswith("Hà Nội")


@pytest.mark.asyncio
async def test_web_search_gioi_han_max_results(patch_client):
    patch_client(response=_FakeResponse(json_data=SEARCH_JSON))
    out = await web_search({"query": "x", "max_results": 2})
    assert len(out["results"]) == 2
    out = await web_search({"query": "x", "max_results": 99})   # cap 10
    assert len(out["results"]) == 3                              # source chỉ có 3


@pytest.mark.asyncio
async def test_web_search_rong_khong_duoc_bia_thong_tin(patch_client):
    patch_client(response=_FakeResponse(json_data={"results": []}))
    out = await web_search({"query": "xyzzy"})
    assert out["ok"] is True and out["results"] == []
    assert "bịa" in out["note"]


@pytest.mark.asyncio
async def test_web_search_searxng_down_bao_ro_va_link_tim_kiem(patch_client):
    """SearXNG down → không treo, trả error + search_url đã điền keyword (§2)."""
    captured = patch_client(exc=RuntimeError("connection refused"))
    out = await web_search({"query": "tin tức mới nhất"})
    assert out["ok"] is False
    assert "SearXNG" in out["error"]
    assert "search_url" in out and "tin+t%C3%B9c" in out["search_url"] or "tin" in out["search_url"]
    assert "không" in out["hint"].lower() or "KHÔNG" in out["hint"]
    # timeout phải được set → app không bao giờ treo (§2)
    assert captured.get("timeout") == pytest.approx(8.0)


@pytest.mark.asyncio
async def test_web_search_query_rong():
    with pytest.raises(WebToolError):
        await web_search({"query": "   "})


@pytest.mark.asyncio
async def test_web_search_spec_hop_le():
    executor = ToolExecutor(
        [WEB_SEARCH_SPEC, FETCH_PAGE_SPEC],
        {"web_search": web_search, "fetch_page": fetch_page},
    )
    with pytest.raises(ToolValidationError):
        from app.services.tools import validate_tool_arguments
        validate_tool_arguments(WEB_SEARCH_SPEC, {})
    assert {s["function"]["name"] for s in executor.specs_for_model()} == {
        "web_search", "fetch_page",
    }


# ---------- fetch_page — SSRF (§2 Safety) ----------

def test_fetch_page_chi_chap_nhan_http_https():
    for bad in ("ftp://example.com", "file:///etc/passwd", "javascript:alert(1)"):
        with pytest.raises(WebToolError, match="http/https"):
            validate_public_url(bad)


@pytest.mark.parametrize("bad_url", [
    "http://localhost:8080/x",
    "http://127.0.0.1/",
    "http://10.1.2.3/",
    "http://192.168.1.10/admin",
    "http://169.254.169.254/latest/meta-data/",   # cloud metadata
    "http://[::1]/",
    "https://0.0.0.0/",
])
def test_fetch_page_chan_mang_noi_bo(bad_url):
    with pytest.raises(WebToolError, match="nội bộ|bị chặn"):
        validate_public_url(bad_url)


def test_fetch_page_url_khong_co_host():
    with pytest.raises(WebToolError):
        validate_public_url("http:///just-a-path")


@pytest.mark.asyncio
async def test_fetch_page_thanh_cong_va_gioi_han_do_dai(patch_client):
    html = "<html><body><h1>Tiêu đề</h1><p>" + ("nội dung trang. " * 900) + "</p></body></html>"
    patch_client(response=_FakeResponse(text=html, content_type="text/html; charset=utf-8"))
    out = await fetch_page({"url": "https://example.com/article"})
    assert out["ok"] is True
    assert "Tiêu đề" in out["content"]
    assert len(out["content"]) <= 8000 + 10        # WEB_FETCH_MAX_CHARS + " …"


@pytest.mark.asyncio
async def test_fetch_page_404_gui_link_cho_nguoi_dung(patch_client):
    patch_client(response=_FakeResponse(status_code=404))
    out = await fetch_page({"url": "https://example.com/missing"})
    assert out["ok"] is False
    assert "404" in out["error"]
    assert out["url"] == "https://example.com/missing"
    assert "mở" in out["hint"]


@pytest.mark.asyncio
async def test_fetch_page_timeout_khong_treo(patch_client):
    import httpx as _httpx
    patch_client(exc=_httpx.ReadTimeout("slow"))
    out = await fetch_page({"url": "https://example.com/slow-article"})
    assert out["ok"] is False
    assert "timeout" in out["error"].lower()


# ---------- parse openUrl (§2 nút Mở) ----------

def test_parse_open_url_hop_le():
    raw = json.dumps({"reply": "Mở YouTube nhé", "postExpression": "happy",
                      "openUrl": "https://www.youtube.com"})
    reply, expr, open_url = parse_ai_reply(raw)
    assert open_url == "https://www.youtube.com"


def test_parse_open_url_sai_schema_bi_bo():
    for bad in ("javascript:alert(1)", "ftp://x.com", 123, None):
        raw = json.dumps({"reply": "x", "postExpression": "idle", "openUrl": bad})
        _, _, open_url = parse_ai_reply(raw)
        assert open_url is None


# ---------- đăng ký tool vào chat (tích hợp với fake provider) ----------

class _ToolFakeProvider(AIProvider):
    """Fake model: gọi web_search như model thật rồi trả reply + openUrl."""
    last_kwargs = None

    async def generate(self, model, system_prompt, history, temperature,
                       tools=None, execute_tool=None):
        type(self).last_kwargs = {
            "system_prompt": system_prompt, "tools": tools,
            "execute_tool": execute_tool,
        }
        await execute_tool("web_search", {"query": "tin tức", "max_results": 5})
        return AIResult(reply="Tin mới nhất từ các nguồn.", post_expression="happy",
                        open_url="https://www.youtube.com/")


@pytest.mark.asyncio
async def test_chat_truyen_tools_sources_va_openurl(client, monkeypatch, patch_client):
    patch_client(response=_FakeResponse(json_data=SEARCH_JSON))
    monkeypatch.setattr(
        "app.services.providers.factory.get_provider",
        lambda name, api_key=None: _ToolFakeProvider(),
    )

    res = client.post("/api/chat", json={
        "conversation_id": None, "message": "Tin tức thời tiết hôm nay?",
    })
    assert res.status_code == 200
    data = res.json()

    # Sources từ tool log → UI hiển thị link
    urls = [s["url"] for s in data["sources"]]
    assert urls == ["https://example.com/weather", "https://example.com/map",
                    "https://example.com/extra"]

    # Nút Mở từ openUrl của model — KHÔNG tự mở ở backend
    assert data["openUrl"] == "https://www.youtube.com/"

    # System prompt có hướng dẫn tìm kiếm + thời điểm hiện tại (§2/§4)
    kw = _ToolFakeProvider.last_kwargs
    assert "web_search" in kw["system_prompt"]
    assert "Thời điểm hiện tại:" in kw["system_prompt"]
    assert "KHÔNG bịa thông tin" in kw["system_prompt"]

    # Tools truyền xuống provider đúng schema (phone_control chỉ có khi đã cấu hình Mika)
    names = {t["function"]["name"] for t in kw["tools"]}
    assert {"web_search", "fetch_page"} <= names
    from app.core.config import get_settings
    s = get_settings()
    expect_phone = s.mika_enabled and s.mika_base_url and s.mika_token
    assert ("phone_control" in names) == bool(expect_phone)
    assert kw["execute_tool"] is not None


def test_chat_khong_web_khi_fallback(client, monkeypatch):
    """Provider lỗi → fallback: sources rỗng, openUrl null (không nổ)."""
    from app.services.providers.base import ProviderError as PE
    monkeypatch.setattr(
        "app.services.providers.factory.get_provider",
        lambda name, api_key=None: _ErrProvider(),
    )
    res = client.post("/api/chat", json={"conversation_id": None, "message": "hi"})
    assert res.status_code == 200
    data = res.json()
    assert data["source"] == "fallback"
    assert data["sources"] == []
    assert data["openUrl"] is None


class _ErrProvider(AIProvider):
    async def generate(self, *args, **kwargs):
        raise ProviderError("boom", retryable=False)
