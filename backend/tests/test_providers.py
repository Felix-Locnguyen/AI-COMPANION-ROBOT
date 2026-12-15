import json
from unittest.mock import AsyncMock

import httpx
import pytest
from openai import (
    APITimeoutError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
)
from ollama import ResponseError

from app.services.providers import factory
from app.services.providers.base import ProviderError
from app.services.providers.ollama import OllamaProvider, _classify as classify_ollama
from app.services.providers.openai import OpenAIProvider, _classify as classify_openai

REPLY = json.dumps({"reply": "Chào bạn!", "postExpression": "happy"})


class _FakeUsage:
    prompt_tokens = 7
    completion_tokens = 3


class _FakeMessage:
    content = REPLY


class _FakeChoice:
    message = _FakeMessage()


class _FakeResponse:
    choices = [_FakeChoice()]
    usage = _FakeUsage()


# ---------- phân loại lỗi (không gọi mạng, không chờ retry) ----------

def test_openai_classify():
    req = httpx.Request("POST", "https://api.openai.com/v1")
    assert classify_openai(APITimeoutError(req)).retryable is True
    assert classify_openai(
        RateLimitError("x", response=httpx.Response(429, request=req), body=None)
    ).retryable is True
    assert classify_openai(
        InternalServerError("x", response=httpx.Response(500, request=req), body=None)
    ).retryable is True
    assert classify_openai(
        BadRequestError("x", response=httpx.Response(400, request=req), body=None)
    ).retryable is False


def test_ollama_classify():
    assert classify_ollama(ResponseError("srv", 503)).retryable is True
    assert classify_ollama(ResponseError("rate", 429)).retryable is True
    assert classify_ollama(ResponseError("bad", 400)).retryable is False
    # Timeout local KHÔNG retry — retry cùng budget 30s với model chậm chỉ kéo dài chờ
    assert classify_ollama(httpx.ReadTimeout("chậm")).retryable is False
    assert classify_ollama(ValueError("lạ")).retryable is False


# ---------- generate có mock (không gọi API thật) ----------

@pytest.mark.asyncio
async def test_openai_generate_mock(monkeypatch):
    provider = OpenAIProvider(api_key="test-key", timeout_seconds=1.0)
    create = AsyncMock(return_value=_FakeResponse())
    monkeypatch.setattr(type(provider._client.chat.completions), "create", create)

    result = await provider.generate(
        "gpt-4o-mini", "yêu cầu JSON", [{"role": "user", "content": "hi"}], 0.7
    )
    assert (result.reply, result.post_expression) == ("Chào bạn!", "happy")
    assert (result.input_tokens, result.output_tokens) == (7, 3)

    kwargs = create.call_args.kwargs
    assert kwargs["model"] == "gpt-4o-mini"
    assert kwargs["temperature"] == 0.7
    assert kwargs["response_format"] == {"type": "json_object"}
    assert kwargs["messages"][0] == {"role": "system", "content": "yêu cầu JSON"}
    assert kwargs["messages"][-1] == {"role": "user", "content": "hi"}


@pytest.mark.asyncio
async def test_ollama_generate_mock(monkeypatch):
    provider = OllamaProvider(base_url="http://localhost:11434", timeout_seconds=1.0)
    chat = AsyncMock(return_value={
        "message": {"content": REPLY},
        "prompt_eval_count": 6,
        "eval_count": 4,
    })
    monkeypatch.setattr(type(provider._client), "chat", chat)

    result = await provider.generate(
        "qwen3:8b", "system đây", [{"role": "assistant", "content": "trước"}], 0.5
    )
    assert (result.reply, result.post_expression) == ("Chào bạn!", "happy")
    assert (result.input_tokens, result.output_tokens) == (6, 4)

    kwargs = chat.call_args.kwargs
    assert kwargs["model"] == "qwen3:8b"
    assert kwargs["format"] == "json"
    assert kwargs["options"] == {"temperature": 0.5}
    assert kwargs["messages"][0] == {"role": "system", "content": "system đây"}
    assert kwargs["messages"][-1] == {"role": "assistant", "content": "trước"}


@pytest.mark.asyncio
async def test_ollama_timeout_khong_retry(monkeypatch):
    """Timeout local → ProviderError ngay lần 1 (không retry 4 lần ~127s)."""
    provider = OllamaProvider(base_url="http://localhost:11434", timeout_seconds=1.0)
    chat = AsyncMock(side_effect=httpx.ReadTimeout("chậm"))
    monkeypatch.setattr(type(provider._client), "chat", chat)

    with pytest.raises(ProviderError) as exc:
        await provider.generate(
            "qwen3:8b", "system", [{"role": "user", "content": "hi"}], 0.5
        )
    assert exc.value.retryable is False
    assert chat.await_count == 1          # trước đây sẽ là 4 lần


# ---------- factory ----------

@pytest.mark.asyncio
async def test_ollama_tool_path_khong_gui_format_json(monkeypatch):
    """format="json" + tools → Ollama KHÔNG emit tool_calls (đã probe thật);
    tool path phải bỏ format, plain path giữ nguyên."""
    from app.services.tools import ToolCallLog

    provider = OllamaProvider(base_url="http://localhost:11434", timeout_seconds=1.0)
    tool_resp = {
        "message": {"content": "",
                    "tool_calls": [{"function": {"name": "web_search",
                                                 "arguments": {"query": "btc"}}}]},
        "prompt_eval_count": 1, "eval_count": 1,
    }
    final_resp = {"message": {"content": REPLY},
                  "prompt_eval_count": 2, "eval_count": 2}
    chat = AsyncMock(side_effect=[tool_resp, final_resp])
    monkeypatch.setattr(type(provider._client), "chat", chat)

    async def exec_tool(name, args):
        return ToolCallLog(name=name, parameters=args, result='{"ok": true}',
                           duration_ms=1, ok=True)

    tools = [{"type": "function", "function": {
        "name": "web_search", "description": "tìm",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
    }}]
    result = await provider.generate(
        "qwen3:8b", "system", [{"role": "user", "content": "giá btc"}], 0.5,
        tools=tools, execute_tool=exec_tool,
    )
    assert result.reply == "Chào bạn!"

    first, second = chat.call_args_list[0].kwargs, chat.call_args_list[1].kwargs
    assert "tools" in first and "format" not in first      # cấm format=json khi có tools
    assert "format" not in second
    assert second["messages"][-1]["role"] == "tool"        # kết quả tool được trả lại model


def test_factory_ollama():
    provider = factory.get_provider("ollama")
    assert isinstance(provider, OllamaProvider)


def test_factory_openai_khi_co_key(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings().model_copy(update={"openai_api_key": "test-key"})
    monkeypatch.setattr(factory, "get_settings", lambda: settings)

    provider = factory.get_provider("openai")
    assert isinstance(provider, OpenAIProvider)


# ---------- OpenAI-compatible (DeepSeek/Groq/Grok/MiMo) ----------

def test_factory_openai_compat_khi_co_key():
    for name in ("deepseek", "groq", "xai", "mimo"):
        assert isinstance(factory.get_provider(name, api_key="test-key"),
                          OpenAIProvider)


def test_factory_compat_dung_base_url():
    provider = factory.get_provider("groq", api_key="test-key")
    assert str(provider._client.base_url).startswith("https://api.groq.com/openai/v1")


def test_factory_thieu_key_nem_provider_error():
    for name in ("deepseek", "groq", "xai", "mimo", "anthropic"):
        with pytest.raises(ProviderError):
            factory.get_provider(name)          # không truyền api_key → 400-style


def test_factory_cache_lai_client_cung_key():
    """#7: cùng (name, key) → CÙNG instance (không dựng lại TCP/TLS mỗi lượt);
    key khác → instance khác."""
    a = factory.get_provider("groq", api_key="cache-key-1")
    b = factory.get_provider("groq", api_key="cache-key-1")
    assert a is b
    c = factory.get_provider("groq", api_key="cache-key-2")
    assert c is not a


def test_factory_claude_khi_co_key():
    from app.services.providers.claude import ClaudeProvider
    provider = factory.get_provider("anthropic", api_key="test-key")
    assert isinstance(provider, ClaudeProvider)


# ---------- Claude (anthropic SDK) ----------

def test_claude_classify():
    from anthropic import (
        APITimeoutError,
        BadRequestError,
        InternalServerError,
        RateLimitError,
    )
    from app.services.providers.claude import _classify as classify_claude

    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    assert classify_claude(APITimeoutError(req)).retryable is True
    assert classify_claude(
        RateLimitError("x", response=httpx.Response(429, request=req), body=None)
    ).retryable is True
    assert classify_claude(
        InternalServerError("x", response=httpx.Response(500, request=req), body=None)
    ).retryable is True
    assert classify_claude(
        BadRequestError("x", response=httpx.Response(400, request=req), body=None)
    ).retryable is False


@pytest.mark.asyncio
async def test_claude_generate_mock(monkeypatch):
    from app.services.providers.claude import ClaudeProvider

    provider = ClaudeProvider(api_key="test-key", timeout_seconds=1.0)

    class _Block:
        type = "text"
        text = REPLY

    class _Usage:
        input_tokens = 5
        output_tokens = 2

    class _Resp:
        content = [_Block()]
        usage = _Usage()

    create = AsyncMock(return_value=_Resp())
    monkeypatch.setattr(type(provider._client.messages), "create", create)

    result = await provider.generate(
        "claude-sonnet-5-5", "system đây", [{"role": "user", "content": "hi"}], 0.7
    )
    assert (result.reply, result.post_expression) == ("Chào bạn!", "happy")
    assert (result.input_tokens, result.output_tokens) == (5, 2)

    kwargs = create.call_args.kwargs
    assert kwargs["model"] == "claude-sonnet-5-5"
    assert kwargs["system"] == "system đây"          # system tách riêng (khác OpenAI)
    assert kwargs["messages"] == [{"role": "user", "content": "hi"}]
    assert kwargs["temperature"] == 0.7
    assert kwargs["max_tokens"] == 1024              # bắt buộc với Messages API
