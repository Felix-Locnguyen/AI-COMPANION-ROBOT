from typing import Any, AsyncIterator

import httpx
from ollama import AsyncClient, ResponseError

from app.services.providers.base import (
    AIProvider,
    AIResult,
    AIStreamChunk,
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
                    raise
                if e.retryable:
                    raise
                # Model không hỗ trợ tool → hạ cấp trả lời thường
        if started:
            return
        async for attempt in retrying():
            with attempt:
                async for chunk in self._stream_once(model, system_prompt, history, temperature):
                    started = True
                    yield chunk
                return
        raise ProviderError("Không gọi được Ollama")

    async def _stream_with_tools(self, model, system_prompt, history, temperature,
                                 tools, execute_tool) -> AsyncIterator[AIStreamChunk]:
        messages = self._messages(system_prompt, history)
        tokens_in = tokens_out = 0
        yielded = False

        for _ in range(MAX_TOOL_ROUNDS):
            raw_parts: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            last_pc = last_ec = None
            try:
                stream = await self._client.chat(
                    model=model, messages=messages,
                    options={"temperature": temperature},
                    tools=tools, stream=True,
                )
                async for chunk in stream:
                    if chunk.get("prompt_eval_count") is not None:
                        last_pc = chunk["prompt_eval_count"]
                    if chunk.get("eval_count") is not None:
                        last_ec = chunk["eval_count"]
                    msg = chunk.get("message") or {}
                    content = msg.get("content") or ""
                    calls = msg.get("tool_calls") or []
                    if calls:
                        tool_calls.extend(calls)
                    if content and not tool_calls:
                        raw_parts.append(content)
                        yielded = True
                        yield AIStreamChunk(delta=content)
            except Exception as e:
                err = _classify(e)
                if yielded:
                    err.retryable = False
                raise err

            if last_pc is not None:
                tokens_in = last_pc
            if last_ec is not None:
                tokens_out = last_ec

            if tool_calls:
                messages.append({
                    "role": "assistant",
                    "content": "".join(raw_parts),
                    "tool_calls": tool_calls,
                })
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

            raw = "".join(raw_parts)
            if not raw:
                raise ProviderError("Ollama trả về nội dung rỗng")
            reply, expr, open_url = parse_ai_reply(raw)
            yield AIStreamChunk(result=AIResult(
                reply=reply, post_expression=expr,
                input_tokens=tokens_in, output_tokens=tokens_out, open_url=open_url,
            ))
            return

        async for chunk in self._stream_once(model, system_prompt, history, temperature):
            yield chunk

    async def _stream_once(self, model, system_prompt, history, temperature,
                           ) -> AsyncIterator[AIStreamChunk]:
        messages = self._messages(system_prompt, history)
        raw_parts: list[str] = []
        tokens_in = tokens_out = 0
        last_pc = last_ec = None
        yielded = False
        try:
            stream = await self._client.chat(
                model=model, messages=messages,
                format="json",                              # JSON mode (plain path)
                options={"temperature": temperature},
                stream=True,
            )
            async for chunk in stream:
                if chunk.get("prompt_eval_count") is not None:
                    last_pc = chunk["prompt_eval_count"]
                if chunk.get("eval_count") is not None:
                    last_ec = chunk["eval_count"]
                content = (chunk.get("message") or {}).get("content") or ""
                if content:
                    raw_parts.append(content)
                    yielded = True
                    yield AIStreamChunk(delta=content)
        except Exception as e:
            err = _classify(e)
            if yielded:
                err.retryable = False
            raise err

        if last_pc is not None:
            tokens_in = last_pc
        if last_ec is not None:
            tokens_out = last_ec
        raw = "".join(raw_parts)
        if not raw:
            raise ProviderError("Ollama trả về nội dung rỗng")
        reply, expr, open_url = parse_ai_reply(raw)
        yield AIStreamChunk(result=AIResult(
            reply=reply, post_expression=expr,
            input_tokens=tokens_in, output_tokens=tokens_out, open_url=open_url,
        ))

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
