import httpx
from ollama import AsyncClient, ResponseError

from app.services.providers.base import (
    AIProvider,
    AIResult,
    ProviderError,
    parse_ai_reply,
    retrying,
)


class OllamaProvider(AIProvider):
    def __init__(self, base_url: str, timeout_seconds: float = 30.0):
        self._client = AsyncClient(host=base_url, timeout=timeout_seconds)

    async def generate(self, model, system_prompt, history, temperature) -> AIResult:
        async for attempt in retrying():
            with attempt:
                return await self._generate_once(model, system_prompt, history, temperature)
        raise ProviderError("Không gọi được Ollama")   # không tới được (reraise=True)

    async def _generate_once(self, model, system_prompt, history, temperature) -> AIResult:
        messages = [{"role": "system", "content": system_prompt}] + [
            {"role": m["role"], "content": m["content"]} for m in history
        ]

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
        reply, expr = parse_ai_reply(raw)

        return AIResult(
            reply=reply,
            post_expression=expr,
            input_tokens=response.get("prompt_eval_count") or 0,
            output_tokens=response.get("eval_count") or 0,
        )


def _classify(e: Exception) -> ProviderError:
    """Chỉ timeout, 429 và 5xx được thử lại."""
    if isinstance(e, ResponseError):
        code = e.status_code
        return ProviderError(
            f"Ollama HTTP {code}: {e}",
            retryable=code == 429 or (isinstance(code, int) and code >= 500),
        )
    if isinstance(e, httpx.TimeoutException):
        return ProviderError(f"Ollama timeout: {e}", retryable=True)
    return ProviderError(f"Lỗi Ollama không xác định: {e}")
