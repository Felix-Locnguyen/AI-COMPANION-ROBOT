"""AI Cube Pha 1 — tool-calling foundation: schema/param validation, executor,
call logging, tool loop (mock SDK, không gọi mạng)."""
import json
import logging
from unittest.mock import AsyncMock

import pytest
from openai import BadRequestError
import httpx

from app.services.providers.openai import OpenAIProvider
from app.services.providers.base import ProviderError, parse_ai_reply
from app.services.tools import (
    ToolCallLog,
    ToolExecutor,
    ToolNotFoundError,
    ToolSpec,
    ToolValidationError,
    validate_tool_arguments,
)

ECHO_SPEC = ToolSpec(
    name="echo_tool",
    description="Trả lại text",
    parameters={
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    },
)

WEATHER_SPEC = ToolSpec(
    name="weather",
    description="Hỏi thời tiết",
    parameters={
        "type": "object",
        "properties": {
            "city": {"type": "string"},
            "unit": {"type": "string", "enum": ["c", "f"]},
        },
        "required": ["city"],
    },
)


# ---------- validate_tool_arguments (§4: validate trước khi chạy) ----------

def test_validate_hop_le():
    assert validate_tool_arguments(ECHO_SPEC, {"text": "hi"}) == {"text": "hi"}
    with pytest.raises(ToolValidationError, match="thiếu tham số bắt buộc 'text'"):
        validate_tool_arguments(ECHO_SPEC, None)          # None → {} → thiếu required


def test_validate_thieu_tham_so_bat_buoc():
    with pytest.raises(ToolValidationError, match="thiếu tham số bắt buộc 'text'"):
        validate_tool_arguments(ECHO_SPEC, {})


def test_validate_sai_kieu():
    with pytest.raises(ToolValidationError, match="phải là kiểu string"):
        validate_tool_arguments(ECHO_SPEC, {"text": 42})


def test_validate_enum():
    with pytest.raises(ToolValidationError, match="một trong"):
        validate_tool_arguments(WEATHER_SPEC, {"city": "Hà Nội", "unit": "k"})
    assert validate_tool_arguments(
        WEATHER_SPEC, {"city": "Hà Nội", "unit": "c"}
    ) == {"city": "Hà Nội", "unit": "c"}


def test_validate_bool_khong_phai_integer():
    spec = ToolSpec("t", "d", {"type": "object",
                               "properties": {"n": {"type": "integer"}}})
    with pytest.raises(ToolValidationError):
        validate_tool_arguments(spec, {"n": True})


# ---------- ToolExecutor ----------

@pytest.mark.asyncio
async def test_executor_chay_thanh_cong_va_log(caplog):
    async def handler(args):
        return {"echo": args["text"]}

    executor = ToolExecutor([ECHO_SPEC], {"echo_tool": handler})
    with caplog.at_level(logging.INFO, logger="app.tools"):
        log = await executor.execute("echo_tool", {"text": "xin"})

    assert log.ok and log.error is None
    assert json.loads(log.result) == {"echo": "xin"}
    assert log.duration_ms >= 0
    assert executor.calls == [log]

    record = next(r for r in caplog.records if r.name == "app.tools")
    assert "tool_call" in record.message
    assert "echo_tool" in record.getMessage()
    assert "duration_ms" in record.getMessage()


@pytest.mark.asyncio
async def test_executor_tool_khong_ton_tai():
    executor = ToolExecutor([ECHO_SPEC], {"echo_tool": lambda a: "x"})
    log = await executor.execute("nope", {})
    assert not log.ok
    assert isinstance(log.error, str) and "không tồn tại" in log.error


@pytest.mark.asyncio
async def test_executor_sai_tham_so_khong_chay_handler():
    ran = []

    def handler(args):
        ran.append(args)
        return "ok"

    executor = ToolExecutor([ECHO_SPEC], {"echo_tool": handler})
    log = await executor.execute("echo_tool", {"text": 123})
    assert not log.ok
    assert "không hợp lệ" in log.error
    assert ran == []                      # không chạy handler khi tham số sai


@pytest.mark.asyncio
async def test_executor_loi_handler_khong_no_chat():
    def handler(args):
        raise RuntimeError("boom")

    executor = ToolExecutor([ECHO_SPEC], {"echo_tool": handler})
    log = await executor.execute("echo_tool", {"text": "x"})
    assert not log.ok
    assert "boom" in log.error
    assert log.duration_ms >= 0


@pytest.mark.asyncio
async def test_executor_handler_async():
    async def handler(args):
        return args["text"].upper()

    executor = ToolExecutor([ECHO_SPEC], {"echo_tool": handler})
    log = await executor.execute("echo_tool", {"text": "vi"})
    assert log.ok and log.result == '"VI"'


# ---------- Tool loop qua OpenAI provider (mock SDK) ----------

REPLY = json.dumps({"reply": "Đã xong!", "postExpression": "happy"})


class _Usage:
    prompt_tokens = 5
    completion_tokens = 2


class _FinalMessage:
    content = REPLY
    tool_calls = None


class _FinalChoice:
    message = _FinalMessage()


class _FinalResponse:
    choices = [_FinalChoice()]
    usage = _Usage()


class _Func:
    name = "echo_tool"
    arguments = '{"text": "hello"}'


class _ToolCall:
    id = "call_1"
    function = _Func()


class _ToolMessage:
    content = None
    tool_calls = [_ToolCall()]


class _ToolChoice:
    message = _ToolMessage()


class _ToolResponse:
    choices = [_ToolChoice()]
    usage = _Usage()


@pytest.mark.asyncio
async def test_openai_tool_loop_goi_tool_roi_tra_loi(monkeypatch):
    provider = OpenAIProvider(api_key="k", timeout_seconds=1.0)
    create = AsyncMock(side_effect=[_ToolResponse(), _FinalResponse()])
    monkeypatch.setattr(type(provider._client.chat.completions), "create", create)

    executed = []

    async def execute_tool(name, args):
        executed.append((name, args))
        return ToolCallLog(name=name, parameters=args, result='"HELLO"',
                           duration_ms=1, ok=True)

    executor = ToolExecutor([ECHO_SPEC], {"echo_tool": lambda a: a["text"].upper()})
    result = await provider.generate(
        "gpt-4o-mini", "yêu cầu JSON",
        [{"role": "user", "content": "xin chào"}], 0.7,
        tools=executor.specs_for_model(), execute_tool=execute_tool,
    )

    assert result.reply == "Đã xong!"
    assert executed == [("echo_tool", {"text": "hello"})]
    assert create.call_count == 2

    # Cấm response_format khi có tools (Groq: json-mode = tool_choice=none → 400)
    for call in create.call_args_list:
        assert "response_format" not in call.kwargs

    # Lượt 2 phải chứa kết quả tool trả lại model
    second_messages = create.call_args_list[1].kwargs["messages"]
    tool_msgs = [m for m in second_messages if m.get("role") == "tool"]
    assert tool_msgs and tool_msgs[0]["content"] == '"HELLO"'
    assert tool_msgs[0]["tool_call_id"] == "call_1"


@pytest.mark.asyncio
async def test_openai_khong_tools_hanh_vi_cu_nguyen(monkeypatch):
    provider = OpenAIProvider(api_key="k", timeout_seconds=1.0)
    create = AsyncMock(return_value=_FinalResponse())
    monkeypatch.setattr(type(provider._client.chat.completions), "create", create)

    result = await provider.generate(
        "gpt-4o-mini", "yêu cầu JSON",
        [{"role": "user", "content": "hi"}], 0.7,
    )
    assert result.reply == "Đã xong!"
    kwargs = create.call_args.kwargs
    assert "tools" not in kwargs


@pytest.mark.asyncio
async def test_openai_tool_bi_tu_choi_ha_cap_khong_tool(monkeypatch):
    """Endpoint/model từ chối tool (400 không retryable) → trả lời thường (graceful)."""
    provider = OpenAIProvider(api_key="k", timeout_seconds=1.0)
    req = httpx.Request("POST", "https://api.openai.com/v1")
    bad = BadRequestError("tools unsupported", response=httpx.Response(400, request=req), body=None)
    create = AsyncMock(side_effect=[bad, _FinalResponse()])
    monkeypatch.setattr(type(provider._client.chat.completions), "create", create)

    async def execute_tool(name, args):
        raise AssertionError("không được chạy tool khi endpoint từ chối")

    executor = ToolExecutor([ECHO_SPEC], {"echo_tool": lambda a: a["text"]})
    result = await provider.generate(
        "gpt-4o-mini", "yêu cầu JSON",
        [{"role": "user", "content": "hi"}], 0.7,
        tools=executor.specs_for_model(), execute_tool=execute_tool,
    )
    assert result.reply == "Đã xong!"
    assert create.call_count == 2


# ---------- parse_ai_reply linh hoạt (tool-path không bật json-mode) ----------

def test_parse_reply_fence_json():
    raw = '```json\n{"reply": "Xin chào", "postExpression": "happy"}\n```'
    reply, expr, open_url = parse_ai_reply(raw)
    assert (reply, expr, open_url) == ("Xin chào", "happy", None)


def test_parse_reply_json_nam_trong_cau_chu():
    raw = 'Tóm tắt như sau: {"reply": "Giá khoảng 46.800 USD", "postExpression": "surprised"} hy vọng hữu ích!'
    reply, expr, _ = parse_ai_reply(raw)
    assert reply == "Giá khoảng 46.800 USD"
    assert expr == "surprised"


def test_parse_reply_van_tu_choi_text_thuan():
    with pytest.raises(ProviderError, match="JSON"):
        parse_ai_reply("không có structure gì cả")
