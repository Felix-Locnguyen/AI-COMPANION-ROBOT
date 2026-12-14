from typing import Any

import httpx
from ollama import AsyncClient, ResponseError

from app.services.providers.base import (
    AIProvider,
    AIResult,
    ProviderError,
    parse_ai_reply,
    retrying,
)
from app.services.tools import MAX_TOOL_ROUNDS


class OllamaProvider(AIProvider):
    def __init__(self, base_url: str, timeout_seconds: float = 30.0):
        self._client = AsyncClient(host=base_url, timeout=timeout_seconds)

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
                # Model không hỗ trợ tool → hạ cấp trả lời thường
        async for attempt in retrying():
            with attempt:
                return await self._generate_once(model, system_prompt, history, temperature)
        raise ProviderError("Không gọi được Ollama")   # không tới được (reraise=True)

    def _messages(self, system_prompt: str, history) -> list[dict[str, Any]]:
        return [{"role": "system", "content": system_prompt}] + [
            {"role": m["role"], "content": m["content"]} for m in history
        ]

    async def _generate_with_tools(self, model, system_prompt, history, temperature,
                                   tools, execute_tool) -> AIResult:
        messages = self._messages(system_prompt, history)
        tokens_in = tokens_out = 0

        for _ in range(MAX_TOOL_ROUNDS):
            try:
                # KHÔNG gửi format="json" khi có tools: JSON-grammar mode của Ollama
                # chặn native tool_calls (đã probe: format+tools → rỗng, tools-only → có).
                # Câu trả lời cuối do system prompt ép JSON + parse_ai_reply linh hoạt.
                response = await self._client.chat(
                    model=model,
                    messages=messages,
                    options={"temperature": temperature},
                    tools=tools,
                )
            except Exception as e:
                raise _classify(e) from e

            tokens_in += response.get("prompt_eval_count") or 0
            tokens_out += response.get("eval_count") or 0

            message = response["message"]
            tool_calls = message.get("tool_calls") or []
            if tool_calls:
                messages.append(message)
                for call in tool_calls:
                    fn = call.get("function") or {}
                    name = fn.get("name") or ""
                    args = fn.get("arguments") or {}
                    if not isinstance(args, dict):
                        try:
                            import json as _json
                            args = _json.loads(args) if isinstance(args, str) else {}
                        except Exception:
                            args = {}
                    log = await execute_tool(name, args)
                    messages.append({
                        "role": "tool",
                        "content": log.result,
                        "tool_name": name,
                    })
                continue

            raw = message.get("content") or ""
            if not raw:
                raise ProviderError("Ollama trả về nội dung rỗng")
            reply, expr, open_url = parse_ai_reply(raw)
            return AIResult(reply=reply, post_expression=expr,
                            input_tokens=tokens_in, output_tokens=tokens_out, open_url=open_url)

        return await self._generate_once(model, system_prompt, history, temperature)

    async def _generate_once(self, model, system_prompt, history, temperature) -> AIResult:
        messages = self._messages(system_prompt, history)

        try:
            response = await self._client.chat(
                model=model,
                messages=messages,
                format="json",                          # JSON mode
                options={"temperature": temperature},
            )
        except Exception as e:
            raise _classify(e) from e

        raw = response["message"]["content"]
        if not raw:
            raise ProviderError("Ollama trả về nội dung rỗng")
        reply, expr, open_url = parse_ai_reply(raw)

        return AIResult(
            reply=reply,
            post_expression=expr,
            input_tokens=response.get("prompt_eval_count") or 0,
            output_tokens=response.get("eval_count") or 0,
            open_url=open_url,
        )


def _classify(e: Exception) -> ProviderError:
    """Chỉ 429 và 5xx được thử lại; timeout local KHÔNG retry (retry cùng
    budget 30s với model chậm là vô ích — chỉ kéo dài thời gian chờ người dùng)."""
    if isinstance(e, ResponseError):
        code = e.status_code
        return ProviderError(
            f"Ollama HTTP {code}: {e}",
            retryable=code == 429 or (isinstance(code, int) and code >= 500),
        )
    if isinstance(e, httpx.TimeoutException):
        return ProviderError(f"Ollama timeout: {e}", retryable=False)
    return ProviderError(f"Lỗi Ollama không xác định: {e}")
