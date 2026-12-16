"""WP-03 — Waterfall: xoay key khi 429 · circuit 5xx · fallback MODEL_FALLBACKS."""
import asyncio

import pytest

from app.db.seed import get_default_user
from app.services.providers import factory
from app.services.providers.base import AIProvider, AIResult, AIStreamChunk, ProviderError
from app.services.providers.circuit import CircuitBreaker
from app.services.providers.keypool import KeyPool
from app.services.providers.waterfall import Waterfall, _parse_fallbacks


def _ok_provider(tag="ok"):
    class P(AIProvider):
        async def generate(self, *a, **k):
            return AIResult(reply=f"trả lời từ {tag}", post_expression="idle",
                            input_tokens=1, output_tokens=1)

        async def generate_stream(self, *a, **k):
            yield AIStreamChunk(result=AIResult(
                reply=f"trả lời từ {tag}", post_expression="idle",
                input_tokens=1, output_tokens=1))
    return P()


def _err_provider(msg):
    class P(AIProvider):
        async def generate(self, *a, **k):
            raise ProviderError(msg, retryable=False)

        async def generate_stream(self, *a, **k):
            raise ProviderError(msg, retryable=False)
            yield  # pragma: no cover — bắt buộc để là async gen
    return P()


def _mk_waterfall(db, *, primary_key, breaker, pool, fallbacks):
    user = get_default_user(db)
    return Waterfall(
        db=db, user=user, primary_name="groq", primary_key=primary_key,
        breaker=breaker, pool=pool, fallbacks=fallbacks,
    )


async def _collect(wf):
    chunks = []
    async for c in wf.generate_stream(
        "qwen/qwen3.8-27b", "sys", [{"role": "user", "content": "hi"}], 0.7,
        tools=[], execute_tool=None,
    ):
        chunks.append(c)
    return chunks


def _clock_breaker_pool():
    clock = {"t": 0.0}
    breaker = CircuitBreaker(failure_threshold=3, reset_timeout_s=30.0,
                             now=lambda: clock["t"])
    pool = KeyPool(cooldown_s=60.0, now=lambda: clock["t"])
    return clock, breaker, pool


def test_parse_fallbacks():
    assert _parse_fallbacks("ollama/qwen3:8b, gemini/gemini-3.5-flash") == [
        ("ollama", "qwen3:8b"), ("gemini", "gemini-3.5-flash"),
    ]
    assert _parse_fallbacks("") == []
    assert _parse_fallbacks("sai-cach") == []


def test_429_xoay_key_sang_key_b(db, monkeypatch):
    """AC2: 429 key A → dùng key B ngay, key A cooldown."""
    _, breaker, pool = _clock_breaker_pool()
    pool.register("groq", ["keyA", "keyB"])
    calls = []

    def fake_get(name, api_key=None):
        calls.append((name, api_key))
        if api_key == "keyA":
            return _err_provider("Groq HTTP 429: Rate limit reached")
        return _ok_provider("keyB")

    monkeypatch.setattr(factory, "get_provider", fake_get)
    wf = _mk_waterfall(db, primary_key="keyA", breaker=breaker, pool=pool,
                       fallbacks=[])

    chunks = asyncio.run(_collect(wf))
    assert chunks[-1].result.reply == "trả lời từ keyB"     # B trả lời
    assert calls == [("groq", "keyA"), ("groq", "keyB")]     # xoay đúng thứ tự
    assert pool.is_usable("groq", "keyA") is False           # A đang cooldown
    assert pool.is_usable("groq", "keyB") is True


def test_401_loai_key_xa_nhang(db, monkeypatch):
    """AC3: 401 → key chết, dùng key B; lần sau key A vẫn bị loại."""
    _, breaker, pool = _clock_breaker_pool()
    pool.register("groq", ["keyA", "keyB"])
    calls = []

    def fake_get(name, api_key=None):
        calls.append(api_key)
        if api_key == "keyA":
            return _err_provider("Groq HTTP 401: Invalid API Key")
        return _ok_provider("keyB")

    monkeypatch.setattr(factory, "get_provider", fake_get)
    wf = _mk_waterfall(db, primary_key="keyA", breaker=breaker, pool=pool,
                       fallbacks=[])
    chunks = asyncio.run(_collect(wf))
    assert chunks[-1].result.reply == "trả lời từ keyB"

    # lượt tiếp: keyA đã chết → chỉ thử keyB
    calls.clear()
    chunks = asyncio.run(_collect(wf))
    assert chunks[-1].result.reply == "trả lời từ keyB"
    assert calls == ["keyB"]                                    # không đụng keyA


def test_5xx_mo_circuit_roi_sang_fallback(db, monkeypatch):
    """AC1: 3 lỗi 5xx → circuit open → bỏ qua provider; AC4: fallback trả lời."""
    clock, breaker, pool = _clock_breaker_pool()
    groq_calls = {"n": 0}
    ollama_calls = {"n": 0}

    def fake_get(name, api_key=None):
        if name == "groq":
            groq_calls["n"] += 1
            return _err_provider("Groq HTTP 500: lỗi server")
        ollama_calls["n"] += 1
        return _ok_provider("ollama")

    monkeypatch.setattr(factory, "get_provider", fake_get)
    # is_configured thật: ollama luôn True; groq primary có key → True
    wf = _mk_waterfall(db, primary_key="key-live", breaker=breaker, pool=pool,
                       fallbacks=[("ollama", "qwen3:8b")])

    for i in range(3):                                   # 3 lượt: fail groq → ollama trả lời
        chunks = asyncio.run(_collect(wf))
        assert chunks[-1].result.reply == "trả lời từ ollama"
    assert groq_calls["n"] == 3
    assert breaker.state_of("groq") == "open"             # AC1 đã mở circuit

    chunks = asyncio.run(_collect(wf))                   # lượt 4: circuit open → bỏ groq
    assert chunks[-1].result.reply == "trả lời từ ollama"
    assert groq_calls["n"] == 3                          # groq KHÔNG được gọi thêm
    assert ollama_calls["n"] == 4


def test_tat_ca_provider_loi_thi_nem_loi_cuoi(db, monkeypatch):
    _, breaker, pool = _clock_breaker_pool()

    def fake_get(name, api_key=None):
        return _err_provider(f"{name} HTTP 500: tất cả chết")

    monkeypatch.setattr(factory, "get_provider", fake_get)
    wf = _mk_waterfall(db, primary_key="key-live", breaker=breaker, pool=pool,
                       fallbacks=[("ollama", "qwen3:8b")])

    with pytest.raises(ProviderError) as exc:
        asyncio.run(_collect(wf))
    assert "500" in str(exc.value)
