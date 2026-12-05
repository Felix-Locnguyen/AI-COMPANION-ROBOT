import httpx
from google import genai
from google.genai import errors as genai_errors

from app.services.providers.base import (
    AIProvider,
    AIResult,
    ProviderError,
    parse_ai_reply,
    retrying,
)


class GeminiProvider(AIProvider):
    def __init__(self, api_key: str, timeout_seconds: float = 30.0):
        self._client = genai.Client(
            api_key=api_key,
            http_options=genai.types.HttpOptions(timeout=int(timeout_seconds * 1000)),
        )

    async def generate(self, model, system_prompt, history, temperature) -> AIResult:
        async for attempt in retrying():
            with attempt:
                return await self._generate_once(model, system_prompt, history, temperature)
        raise ProviderError("Không gọi được Gemini")   # không tới được (reraise=True)

    async def _generate_once(self, model, system_prompt, history, temperature) -> AIResult:
        contents = [
            genai.types.Content(
                role="user" if m["role"] == "user" else "model",   # assistant → model
                parts=[genai.types.Part(text=m["content"])],
            )
            for m in history
        ]
        config = genai.types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=genai.types.Schema( # ép JSON đúng 2 trường
                type=genai.types.Type.OBJECT,
                properties={
                    "reply": genai.types.Schema(type=genai.types.Type.STRING),
                    "postExpression": genai.types.Schema(
                        type=genai.types.Type.STRING,
                        enum=["idle", "happy", "surprised"],
                    ),
                },
                required=["reply", "postExpression"],
            ),
        )

        try:
            response = await self._client.aio.models.generate_content(
                model=model, contents=contents, config=config,
            )
        except genai_errors.APIError as e:                     # HTTP lỗi từ Google
            raise _classify(e) from e
        except httpx.TimeoutException as e:                    # timeout mạng
            raise ProviderError(f"Gemini timeout: {e}", retryable=True) from e
        except Exception as e:                                 # lỗi khác → fallback ngay
            raise ProviderError(f"Lỗi Gemini không xác định: {e}") from e

        raw = response.text
        if not raw:
            raise ProviderError("Gemini trả về nội dung rỗng")
        reply, expr = parse_ai_reply(raw)

        usage = response.usage_metadata
        return AIResult(
            reply=reply,
            post_expression=expr,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=(usage.candidates_token_count or 0) if usage else 0,
        )


def _classify(e: genai_errors.APIError) -> ProviderError:
    """Chỉ 429 và 5xx được thử lại; các lỗi khác (400, 401...) rơi về fallback ngay."""
    code = e.code
    retryable = code == 429 or (isinstance(code, int) and code >= 500)
    return ProviderError(f"Gemini HTTP {code}: {e}", retryable=retryable)