"""WP-04 — search provider router + fallback + trust (mock HTTP, không mạng thật)."""
import json

import httpx
import pytest

from app.core.config import get_settings
from app.services.search import SearchError, get_search_provider, provider_names
from app.services.search.base import SearchHit
from app.services.tools import web as web_module


class _FakeResponse:
    def __init__(self, json_data=None, status=200):
        self._json = json_data
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._json


def _patch_httpx(monkeypatch, handler):
    """Thay httpx.AsyncClient (toàn cục) — handler(method, url, kwargs) → FakeResponse | raise."""

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, **kw):
            return handler("GET", url, kw)

        async def post(self, url, **kw):
            return handler("POST", url, kw)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)


def _set_search(monkeypatch, provider, fallbacks="", key=""):
    s = get_settings().model_copy(update={
        "search_provider": provider,
        "search_fallbacks": fallbacks,
        "search_api_key": key,
    })
    monkeypatch.setattr(web_module, "get_settings", lambda: s)
    # search provider modules đọc get_settings từ module của chúng
    import app.services.search.searxng as m_s
    import app.services.search.you as m_y
    import app.services.search.jina as m_j
    import app.services.search.exa as m_e
    import app.services.search.deepseek as m_d
    import app.services.search.ollama as m_o
    for m in (m_s, m_y, m_j, m_e, m_d, m_o):
        monkeypatch.setattr(m, "get_settings", lambda: s)


# ---------- factory ----------

def test_danh_sach_provider():
    names = provider_names()
    assert {"searxng", "you", "jina", "exa", "deepseek", "ollama"} <= set(names)
    with pytest.raises(SearchError):
        get_search_provider("khong-ton-tai")


# ---------- router: fallback theo thứ tự cấu hình ----------

@pytest.mark.asyncio
async def test_chinh_thanh_cong_khong_ro_provider_ke_tien(monkeypatch):
    _set_search(monkeypatch, provider="searxng")

    def handler(method, url, kw):
        assert method == "GET" and "format=json" in url and "q=" in url
        return _FakeResponse({"results": [
            {"title": "T", "url": "https://t.example", "content": "s"},
        ]})

    _patch_httpx(monkeypatch, handler)
    out = await web_module.web_search({"query": "tin tức", "max_results": 5})
    assert out["ok"] is True
    assert out["provider"] == "searxng"
    assert out["results"][0]["trust"] == "untrusted"          # AC: trust label
    assert "degraded" not in out


@pytest.mark.asyncio
async def test_provider_chinh_loi_fallback_thanh_cong(monkeypatch):
    """AC: lỗi provider chính → thử fallback theo thứ tự; KHÔNG âm thầm đổi
    (kết quả ghi rõ provider dùng + degraded list lỗi của provider trước)."""
    _set_search(monkeypatch, provider="searxng", fallbacks="you")

    def handler(method, url, kw):
        if "searxng" in url:
            raise httpx.ConnectError("chết rồi")
        assert "api.you.com" in url                                  # fallback được thử
        return _FakeResponse({"results": {"web": [
            {"title": "Y", "url": "https://y.example", "description": "d"},
        ]}})

    _patch_httpx(monkeypatch, handler)
    out = await web_module.web_search({"query": "hỏi", "max_results": 5})
    assert out["ok"] is True
    assert out["provider"] == "you"
    assert out["results"][0]["url"] == "https://y.example"
    assert any("SearXNG" in e for e in out["degraded"])          # lỗi provider trước được báo


@pytest.mark.asyncio
async def test_tat_ca_loi_bao_ro_tung_provider(monkeypatch):
    _set_search(monkeypatch, provider="searxng", fallbacks="you")

    def handler(method, url, kw):
        raise httpx.ConnectError("tất cả chết")

    _patch_httpx(monkeypatch, handler)
    out = await web_module.web_search({"query": "x", "max_results": 3})
    assert out["ok"] is False
    assert "SearXNG" in out["error"]                              # test cũ giữ nguyên
    assert "you.com" in out["error"] or "you" in out["error"]     # nêu rõ fallback cũng lỗi
    assert "search_url" in out                                    # searxng trong chain → có link
    assert "KHÔNG" in out["hint"]


@pytest.mark.asyncio
async def test_ket_qua_rong_khong_phai_loi(monkeypatch):
    _set_search(monkeypatch, provider="searxng")
    _patch_httpx(monkeypatch, lambda m, u, k: _FakeResponse({"results": []}))
    out = await web_module.web_search({"query": "không có gì", "max_results": 5})
    assert out["ok"] is True and out["results"] == []
    assert "KHÔNG" in out["note"]


# ---------- parse từng provider (response thật đã chốt từ Mika source) ----------

@pytest.mark.asyncio
async def test_jina_parse(monkeypatch):
    _set_search(monkeypatch, provider="jina", key="k1")
    _patch_httpx(monkeypatch, lambda m, u, k: _FakeResponse({"data": [
        {"title": "J", "url": "https://j.example", "description": "jd"},
    ]}))
    hits = await get_search_provider("jina").search("q", 5)
    assert hits[0].url == "https://j.example" and hits[0].trust == "untrusted"


@pytest.mark.asyncio
async def test_exa_parse_highlights(monkeypatch):
    _set_search(monkeypatch, provider="exa", key="k1")
    _patch_httpx(monkeypatch, lambda m, u, k: _FakeResponse({"results": [
        {"title": "E", "url": "https://e.example", "highlights": ["một", "hai"]},
    ]}))
    hits = await get_search_provider("exa").search("q", 5)
    assert hits[0].snippet == "một … hai"


@pytest.mark.asyncio
async def test_deepseek_parse_snippet_then_summary(monkeypatch):
    _set_search(monkeypatch, provider="deepseek", key="k1")
    _patch_httpx(monkeypatch, lambda m, u, k: _FakeResponse({"results": [
        {"title": "D", "url": "https://d.example", "summary": "tóm tắt"},
        {"title": "D2", "url": "https://d2.example", "snippet": "snippet"},
    ]}))
    hits = await get_search_provider("deepseek").search("q", 5)
    assert hits[0].snippet == "tóm tắt"
    assert hits[1].snippet == "snippet"


@pytest.mark.asyncio
async def test_ollama_parse_content(monkeypatch):
    _set_search(monkeypatch, provider="ollama", key="k1")
    _patch_httpx(monkeypatch, lambda m, u, k: _FakeResponse({"results": [
        {"title": "O", "url": "https://o.example", "content": "nội dung"},
    ]}))
    hits = await get_search_provider("ollama").search("q", 5)
    assert hits[0].snippet == "nội dung"


@pytest.mark.asyncio
async def test_you_keyless_url_va_keyed(monkeypatch):
    # keyless → GET api.you.com
    _set_search(monkeypatch, provider="you", key="")
    seen = {}

    def handler(method, url, kw):
        seen["method"], seen["url"] = method, url
        return _FakeResponse({"results": {"web": [
            {"title": "Y", "url": "https://y.example", "snippets": ["s1"]},
        ]}})

    _patch_httpx(monkeypatch, handler)
    hits = await get_search_provider("you").search("tin", 5)
    assert seen["method"] == "GET" and "api.you.com" in seen["url"]
    assert hits[0].snippet == "s1"                                # description thiếu → snippets[0]

    # có key → POST ydc-index.io + X-API-Key
    _set_search(monkeypatch, provider="you", key="yk")

    def handler2(method, url, kw):
        assert method == "POST" and "ydc-index.io" in url
        assert kw.get("headers", {}).get("X-API-Key") == "yk"
        return _FakeResponse({"results": {"web": []}})

    _patch_httpx(monkeypatch, handler2)
    assert await get_search_provider("you").search("tin", 5) == []  # results:{} → rỗng, không lỗi
