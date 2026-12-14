import json
from typing import Any, Awaitable, Callable

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
)

from app.services.providers.base import (
    AIProvider,
    AIResult,
    ProviderError,
    parse_ai_reply,
    retrying,
)
from app.services.tools import MAX_TOOL_ROUNDS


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
                response = await self._client.chat.completions.create(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    tools=tools,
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
