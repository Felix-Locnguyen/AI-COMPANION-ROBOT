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
    assert classify_ollama(httpx.ReadTimeout("chậm")).retryable is True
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
        "llama3.1", "system đây", [{"role": "assistant", "content": "trước"}], 0.5
    )
    assert (result.reply, result.post_expression) == ("Chào bạn!", "happy")
    assert (result.input_tokens, result.output_tokens) == (6, 4)

    kwargs = chat.call_args.kwargs
    assert kwargs["model"] == "llama3.1"
    assert kwargs["format"] == "json"
    assert kwargs["options"] == {"temperature": 0.5}
    assert kwargs["messages"][0] == {"role": "system", "content": "system đây"}
    assert kwargs["messages"][-1] == {"role": "assistant", "content": "trước"}


# ---------- factory ----------

def test_factory_ollama():
    provider = factory.get_provider("ollama")
    assert isinstance(provider, OllamaProvider)


def test_factory_openai_khi_co_key(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings().model_copy(update={"openai_api_key": "test-key"})
    monkeypatch.setattr(factory, "get_settings", lambda: settings)

    provider = factory.get_provider("openai")
    assert isinstance(provider, OpenAIProvider)
