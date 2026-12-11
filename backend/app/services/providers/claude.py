from anthropic import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncAnthropic,
)

from app.services.providers.base import (
    AIProvider,
    AIResult,
    ProviderError,
    parse_ai_reply,
    retrying,
)
from app.services.tools import MAX_TOOL_ROUNDS

MAX_TOKENS = 1024        # trả lời chat ngắn (JSON 2 trường)


class ClaudeProvider(AIProvider):
    def __init__(self, api_key: str, timeout_seconds: float = 30.0):
        self._client = AsyncAnthropic(
            api_key=api_key,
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
                # Model không hỗ trợ tool → hạ cấp trả lời thường
        async for attempt in retrying():
            with attempt:
                return await self._generate_once(model, system_prompt, history, temperature)
        raise ProviderError("Không gọi được Claude")   # không tới được (reraise=True)

    async def _generate_with_tools(self, model, system_prompt, history, temperature,
                                   tools, execute_tool) -> AIResult:
        # Anthropic: tools dạng {name, description, input_schema}
        anthropic_tools = [
            {
                "name": t["function"]["name"],
                "description": t["function"]["description"],
                "input_schema": t["function"]["parameters"],
            }
            for t in tools
        ]
        messages = [{"role": m["role"], "content": m["content"]} for m in history]
        tokens_in = tokens_out = 0

        for _ in range(MAX_TOOL_ROUNDS):
            try:
                response = await self._client.messages.create(
                    model=model,
                    system=system_prompt,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=MAX_TOKENS,
                    tools=anthropic_tools,
                )
            except Exception as e:
                raise _classify(e) from e

            tokens_in += response.usage.input_tokens
            tokens_out += response.usage.output_tokens

            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if tool_uses:
                messages.append({"role": "assistant", "content": response.content})
                results = []
                for block in tool_uses:
                    log = await execute_tool(block.name, dict(block.input or {}))
                    results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": log.result,
                    })
                messages.append({"role": "user", "content": results})
                continue

            raw = "".join(
                block.text for block in response.content if block.type == "text"
            )
            if not raw:
                raise ProviderError("Claude trả về nội dung rỗng")
            reply, expr, open_url = parse_ai_reply(raw)
            return AIResult(reply=reply, post_expression=expr,
                            input_tokens=tokens_in, output_tokens=tokens_out, open_url=open_url)

        return await self._generate_once(model, system_prompt, history, temperature)

    async def _generate_once(self, model, system_prompt, history, temperature) -> AIResult:
        # Anthropic tách system riêng — không gửi qua role "system" trong messages
        messages = [{"role": m["role"], "content": m["content"]} for m in history]
        try:
            response = await self._client.messages.create(
                model=model,
                system=system_prompt,
                messages=messages,
                temperature=temperature,
                max_tokens=MAX_TOKENS,   # bắt buộc với Messages API
            )
        except Exception as e:
            raise _classify(e) from e

        raw = "".join(
            block.text for block in response.content if block.type == "text"
        )
        if not raw:
            raise ProviderError("Claude trả về nội dung rỗng")
        reply, expr, open_url = parse_ai_reply(raw)

        usage = response.usage
        return AIResult(
            reply=reply,
            post_expression=expr,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            open_url=open_url,
        )


def _classify(e: Exception) -> ProviderError:
    """Chỉ timeout, 429 và 5xx được thử lại; 400/401... rơi về fallback ngay."""
    if isinstance(e, APITimeoutError):            # ⊂ APIConnectionError — check trước
        return ProviderError(f"Claude timeout: {e}", retryable=True)
    if isinstance(e, APIStatusError):
        code = e.status_code
        return ProviderError(f"Claude HTTP {code}: {e}",
                             retryable=code == 429 or code >= 500)
    if isinstance(e, APIConnectionError):
        return ProviderError(f"Claude lỗi kết nối: {e}")
    return ProviderError(f"Lỗi Claude không xác định: {e}")
