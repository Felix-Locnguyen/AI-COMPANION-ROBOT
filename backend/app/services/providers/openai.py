import json
from typing import Any, AsyncIterator, Awaitable, Callable

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
)

from app.services.providers.base import (
    AIProvider,
    AIResult,
    AIStreamChunk,
    ProviderError,
    parse_ai_reply,
    retrying,
)
from app.services.tools import MAX_TOOL_ROUNDS

# Groq (qwen) thường 400 khi model gọi tool thiếu tham số — nhận diện để nudge
_TOOL_400_MARKERS = (
    "tool call validation",
    "did not match schema",
    "but model called a tool",
    "missing propert",
)

_TOOL_NUDGE = {
    "role": "user",
    "content": (
        "Lần trước bạn gọi tool sai/thiếu tham số. Nếu gọi lại: web_search cần "
        "query; fetch_page cần url — điền ĐỦ tham số, không dùng object rỗng. "
        "Không cần tool thì trả lời JSON thường."
    ),
}


def _is_tool_validation(e: Exception) -> bool:
    """400 'tool call validation' của Groq — do model gọi tool thiếu/sai tham số."""
    s = str(e)
    return any(m in s for m in _TOOL_400_MARKERS)


class OpenAIProvider(AIProvider):
    """OpenAI và các endpoint tương thích (DeepSeek/Groq/Grok/MiMo) — qua base_url."""

    def __init__(self, api_key: str, timeout_seconds: float = 30.0,
                 base_url: str | None = None, label: str = "OpenAI"):
        self._label = label
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,          # None → api.openai.com (mặc định SDK)
            timeout=timeout_seconds,
            max_retries=0,              # tenacity tự retry — SDK không retry chồng thêm
        )

    async def generate(self, model, system_prompt, history, temperature,
                       tools=None, execute_tool=None) -> AIResult:
        if tools and execute_tool is not None:
            try:
                async for attempt in retrying():
                    with attempt:
                        return await self._generate_with_tools(
                            model, system_prompt, history, temperature,
                            tools, execute_tool,
                        )
            except ProviderError as e:
                if e.retryable:
                    raise
                # Không retryable (vd model/endpoint từ chối tool) → hạ cấp: trả lời thường
        async for attempt in retrying():
            with attempt:
                return await self._generate_once(model, system_prompt, history, temperature)
        raise ProviderError(f"Không gọi được {self._label}")   # không tới được (reraise=True)

    # ------------------------------------------------------------------
    # Streaming (S4) — yield delta (JSON thô) rồi đúng một chunk result.
    # Retry CHỈ trước delta đầu; sau khi stream lỗi → không retry, không hạ cấp.
    # ------------------------------------------------------------------

    async def generate_stream(self, model, system_prompt, history, temperature,
                              tools=None, execute_tool=None) -> AsyncIterator[AIStreamChunk]:
        started = False
        if tools and execute_tool is not None:
            try:
                async for attempt in retrying():
                    with attempt:
                        async for chunk in self._stream_with_tools(
                            model, system_prompt, history, temperature,
                            tools, execute_tool,
                        ):
                            started = True
                            yield chunk
                        return
            except ProviderError as e:
                if started:
                    raise               # đã stream một phần → không retry/không hạ cấp
                if e.retryable:
                    raise
                # Không retryable (model từ chối tool) → hạ cấp: trả lời thường
        if started:
            return
        async for attempt in retrying():
            with attempt:
                async for chunk in self._stream_once(model, system_prompt, history, temperature):
                    started = True
                    yield chunk
                return
        raise ProviderError(f"Không gọi được {self._label}")

    async def _create_stream(self, **kwargs):
        """create(stream=True) + stream_options; endpoint tương thích từ chối
        stream_options (400) → thử lại một lần không có (usage=0)."""
        try:
            return await self._client.chat.completions.create(
                stream=True, stream_options={"include_usage": True}, **kwargs
            )
        except APIStatusError as e:
            if e.status_code == 400 and "stream_options" in str(e):
                return await self._client.chat.completions.create(stream=True, **kwargs)
            raise

    async def _create_tool_round(self, *, stream: bool, messages, model,
                                 temperature, tools):
        """1 lượt gọi tool. Groq (qwen) hay 400 'tool call validation' khi model
        gọi tool thiếu tham số (object rỗng) → nudge rồi thử lại tối đa 2 lần
        (400 trả về nhanh, không tốn nhiều thời gian); vẫn lỗi → ném — caller
        hạ cấp sang plain path như cũ."""
        attempt_messages = messages
        for attempt in range(3):
            try:
                if stream:
                    return await self._create_stream(
                        model=model, messages=attempt_messages,
                        temperature=temperature, tools=tools,
                    )
                return await self._client.chat.completions.create(
                    model=model, messages=attempt_messages,
                    temperature=temperature, tools=tools,
                )
            except APIStatusError as e:
                if (e.status_code == 400 and attempt < 2
                        and _is_tool_validation(e)):
                    # Nudge chỉ gắn vào lần thử lại — không làm bẩn history caller
                    attempt_messages = [*messages, _TOOL_NUDGE]
                    continue
                raise
        raise AssertionError("unreachable")

    async def _stream_with_tools(self, model, system_prompt, history, temperature,
                                 tools, execute_tool) -> AsyncIterator[AIStreamChunk]:
        system = self._system(system_prompt)
        messages: list[dict[str, Any]] = [{"role": "system", "content": system}] + [
            {"role": m["role"], "content": m["content"]} for m in history
        ]
        tokens_in = tokens_out = 0
        yielded = False

        for _ in range(MAX_TOOL_ROUNDS):
            tool_acc: dict[int, dict[str, str]] = {}
            raw_parts: list[str] = []
            round_has_tool_call = False
            round_yielded = False      # round này đã yield gì chưa (retry an toàn?)
            round_tries = 0
            while True:
                try:
                    stream = await self._create_stream(
                        model=model,
                        messages=(messages if round_tries == 0
                                  else [*messages, _TOOL_NUDGE]),
                        temperature=temperature, tools=tools,
                    )
                    async for chunk in stream:
                        if chunk.usage:                    # chỉ chunk cuối có usage
                            tokens_in = chunk.usage.prompt_tokens or 0
                            tokens_out = chunk.usage.completion_tokens or 0
                        if not chunk.choices:
                            continue
                        delta = chunk.choices[0].delta
                        if delta and delta.tool_calls:
                            round_has_tool_call = True
                            for tc in delta.tool_calls:
                                acc = tool_acc.setdefault(
                                    tc.index, {"id": "", "name": "", "arguments": ""}
                                )
                                if tc.id:
                                    acc["id"] = tc.id
                                if tc.function:
                                    if tc.function.name:
                                        acc["name"] = tc.function.name
                                    if tc.function.arguments:
                                        acc["arguments"] += tc.function.arguments
                        if delta and delta.content and not round_has_tool_call:
                            raw_parts.append(delta.content)
                            yielded = True
                            round_yielded = True
                            yield AIStreamChunk(delta=delta.content)
                    break                               # round hoàn tất
                except Exception as e:
                    # Groq validate tool-args lúc KẾT THÚC stream (không phải lúc
                    # create) → nudge + thử lại round (tối đa 2), chỉ khi round
                    # chưa yield gì (không replay text đã gửi).
                    if (round_tries < 2 and not round_yielded
                            and _is_tool_validation(e)):
                        round_tries += 1
                        tool_acc.clear()
                        raw_parts.clear()
                        round_has_tool_call = False
                        continue
                    err = _classify(e, self._label)
                    if yielded:
                        err.retryable = False       # đã gửi text → không được retry
                    raise err

            if tool_acc:
                # Round có tool_calls → thực thi; content round này (≈ rỗng) bỏ.
                messages.append({
                    "role": "assistant",
                    "content": "".join(raw_parts),
                    "tool_calls": [
                        {"id": tool_acc[i]["id"] or f"call_{i}", "type": "function",
                         "function": {"name": tool_acc[i]["name"],
                                      "arguments": tool_acc[i]["arguments"] or "{}"}}
                        for i in sorted(tool_acc)
                    ],
                })
                for i in sorted(tool_acc):
                    try:
                        args = json.loads(tool_acc[i]["arguments"] or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    log = await execute_tool(tool_acc[i]["name"], args)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_acc[i]["id"] or f"call_{i}",
                        "content": log.result,
                    })
                continue

            raw = "".join(raw_parts)
            if not raw:
                raise ProviderError(f"{self._label} trả về nội dung rỗng")
            reply, expr, open_url = parse_ai_reply(raw)
            yield AIStreamChunk(result=AIResult(
                reply=reply, post_expression=expr,
                input_tokens=tokens_in, output_tokens=tokens_out, open_url=open_url,
            ))
            return

        # Vượt số vòng → trả lời thường một lần cuối (stream)
        async for chunk in self._stream_once(model, system_prompt, history, temperature):
            yield chunk

    async def _stream_once(self, model, system_prompt, history, temperature,
                           ) -> AsyncIterator[AIStreamChunk]:
        messages = [{"role": "system", "content": self._system(system_prompt)}] + [
            {"role": m["role"], "content": m["content"]} for m in history
        ]
        tokens_in = tokens_out = 0
        yielded = False
        raw_parts: list[str] = []
        try:
            stream = await self._create_stream(
                model=model, messages=messages, temperature=temperature,
                response_format={"type": "json_object"},
            )
            async for chunk in stream:
                if chunk.usage:
                    tokens_in = chunk.usage.prompt_tokens or 0
                    tokens_out = chunk.usage.completion_tokens or 0
                if not chunk.choices:
                    continue
                content = chunk.choices[0].delta.content
                if content:
                    raw_parts.append(content)
                    yielded = True
                    yield AIStreamChunk(delta=content)
        except Exception as e:
            err = _classify(e, self._label)
            if yielded:
                err.retryable = False
            raise err

        raw = "".join(raw_parts)
        if not raw:
            raise ProviderError(f"{self._label} trả về nội dung rỗng")
        reply, expr, open_url = parse_ai_reply(raw)
        yield AIStreamChunk(result=AIResult(
            reply=reply, post_expression=expr,
            input_tokens=tokens_in, output_tokens=tokens_out, open_url=open_url,
        ))

    async def _generate_with_tools(self, model, system_prompt, history, temperature,
                                   tools, execute_tool) -> AIResult:
        system = self._system(system_prompt)
        messages: list[dict[str, Any]] = [{"role": "system", "content": system}] + [
            {"role": m["role"], "content": m["content"]} for m in history
        ]
        tokens_in = tokens_out = 0

        for _ in range(MAX_TOOL_ROUNDS):
            try:
                # KHÔNG gửi response_format khi có tools: Groq coi json-mode là
                # tool_choice=none → model vẫn gọi tool → HTTP 400
                # ("Tool choice is none, but model called a tool"). JSON cuối do
                # system prompt ép + parse_ai_reply linh hoạt.
                response = await self._create_tool_round(
                    stream=False, messages=messages, model=model,
                    temperature=temperature, tools=tools,
                )
            except Exception as e:
                raise _classify(e, self._label) from e

            usage = response.usage
            if usage:
                tokens_in += usage.prompt_tokens or 0
                tokens_out += usage.completion_tokens or 0

            message = response.choices[0].message
            if message.tool_calls:
                messages.append({
                    "role": "assistant",
                    "content": message.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments or "{}",
                            },
                        }
                        for tc in message.tool_calls
                    ],
                })
                for tc in message.tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    log = await execute_tool(tc.function.name, args)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": log.result,
                    })
                continue

            raw = message.content
            if not raw:
                raise ProviderError(f"{self._label} trả về nội dung rỗng")
            reply, expr, open_url = parse_ai_reply(raw)
            return AIResult(reply=reply, post_expression=expr,
                            input_tokens=tokens_in, output_tokens=tokens_out, open_url=open_url)

        # Vượt số vòng → bỏ tool, trả lời thường một lần cuối
        return await self._generate_once(model, system_prompt, history, temperature)

    def _system(self, system_prompt: str) -> str:
        system = system_prompt
        if "json" not in system.lower():
            # JSON mode từ chối request nếu messages không nhắc "json"
            system += '\n\nBắt buộc trả về JSON có trường "reply" và "postExpression".'
        return system

    async def _generate_once(self, model, system_prompt, history, temperature) -> AIResult:
        messages = [{"role": "system", "content": self._system(system_prompt)}] + [
            {"role": m["role"], "content": m["content"]} for m in history
        ]

        try:
            response = await self._client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                response_format={"type": "json_object"},   # JSON mode
            )
        except Exception as e:
            raise _classify(e, self._label) from e

        raw = response.choices[0].message.content
        if not raw:
            raise ProviderError(f"{self._label} trả về nội dung rỗng")
        reply, expr, open_url = parse_ai_reply(raw)

        usage = response.usage
        return AIResult(
            reply=reply,
            post_expression=expr,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            open_url=open_url,
        )


def _classify(e: Exception, label: str = "OpenAI") -> ProviderError:
    """Chỉ timeout, 429 và 5xx được thử lại; 400/401... rơi về fallback ngay."""
    if isinstance(e, APITimeoutError):            # ⊂ APIConnectionError — check trước
        return ProviderError(f"{label} timeout: {e}", retryable=True)
    if isinstance(e, APIStatusError):
        code = e.status_code
        return ProviderError(f"{label} HTTP {code}: {e}",
                             retryable=code == 429 or code >= 500)
    if isinstance(e, APIConnectionError):
        return ProviderError(f"{label} lỗi kết nối: {e}")   # không phải timeout
    return ProviderError(f"Lỗi {label} không xác định: {e}")
