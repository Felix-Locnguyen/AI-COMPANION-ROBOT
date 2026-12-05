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


class OpenAIProvider(AIProvider):
    def __init__(self, api_key: str, timeout_seconds: float = 30.0):
        self._client = AsyncOpenAI(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=0,          # tenacity tự retry — SDK không retry chồng thêm
        )

    async def generate(self, model, system_prompt, history, temperature) -> AIResult:
        async for attempt in retrying():
            with attempt:
                return await self._generate_once(model, system_prompt, history, temperature)
        raise ProviderError("Không gọi được OpenAI")   # không tới được (reraise=True)

    async def _generate_once(self, model, system_prompt, history, temperature) -> AIResult:
        system = system_prompt
        if "json" not in system.lower():
            # JSON mode từ chối request nếu messages không nhắc "json"
            system += '\n\nBắt buộc trả về JSON có trường "reply" và "postExpression".'
        messages = [{"role": "system", "content": system}] + [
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
            raise _classify(e) from e

        raw = response.choices[0].message.content
        if not raw:
            raise ProviderError("OpenAI trả về nội dung rỗng")
        reply, expr = parse_ai_reply(raw)

        usage = response.usage
        return AIResult(
            reply=reply,
            post_expression=expr,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
        )


def _classify(e: Exception) -> ProviderError:
    """Chỉ timeout, 429 và 5xx được thử lại; 400/401... rơi về fallback ngay."""
    if isinstance(e, APITimeoutError):
        return ProviderError(f"OpenAI timeout: {e}", retryable=True)
    if isinstance(e, APIStatusError):
        code = e.status_code
        return ProviderError(f"OpenAI HTTP {code}: {e}",
                             retryable=code == 429 or code >= 500)
    if isinstance(e, APIConnectionError):
        return ProviderError(f"OpenAI lỗi kết nối: {e}")   # không phải timeout
    return ProviderError(f"Lỗi OpenAI không xác định: {e}")
