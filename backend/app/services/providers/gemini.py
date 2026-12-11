from typing import Any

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
from app.services.tools import MAX_TOOL_ROUNDS

_GENAI_TYPES = {
    "object": genai.types.Type.OBJECT,
    "string": genai.types.Type.STRING,
    "integer": genai.types.Type.INTEGER,
    "number": genai.types.Type.NUMBER,
    "boolean": genai.types.Type.BOOLEAN,
    "array": genai.types.Type.ARRAY,
}


def _to_genai_schema(schema: dict[str, Any]) -> genai.types.Schema:
    """JSON-schema (OpenAI style) → google-genai Schema."""
    out = genai.types.Schema()
    declared = schema.get("type")
    if declared:
        out.type = _GENAI_TYPES.get(str(declared).lower(), genai.types.Type.STRING)
    if schema.get("description"):
        out.description = str(schema["description"])
    if schema.get("properties"):
        out.properties = {
            key: _to_genai_schema(sub)
            for key, sub in schema["properties"].items()
        }
    if schema.get("required"):
        out.required = list(schema["required"])
    if schema.get("enum"):
        out.enum = [str(v) for v in schema["enum"]]
    if schema.get("items"):
        out.items = _to_genai_schema(schema["items"])
    return out


class GeminiProvider(AIProvider):
    def __init__(self, api_key: str, timeout_seconds: float = 30.0):
        self._client = genai.Client(
            api_key=api_key,
            http_options=genai.types.HttpOptions(timeout=int(timeout_seconds * 1000)),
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
        raise ProviderError("Không gọi được Gemini")   # không tới được (reraise=True)

    def _contents(self, history) -> list[genai.types.Content]:
        return [
            genai.types.Content(
                role="user" if m["role"] == "user" else "model",   # assistant → model
                parts=[genai.types.Part(text=m["content"])],
            )
            for m in history
        ]

    async def _generate_with_tools(self, model, system_prompt, history, temperature,
                                   tools, execute_tool) -> AIResult:
        declarations = [
            genai.types.FunctionDeclaration(
                name=t["function"]["name"],
                description=t["function"]["description"],
                parameters=_to_genai_schema(t["function"].get("parameters") or {}),
            )
            for t in tools
        ]
        # Path tool: KHÔNG dùng response_schema (conflict với function calling);
        # JSON cuối vẫn do system prompt ép.
        config = genai.types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            tools=[genai.types.Tool(function_declarations=declarations)],
        )
        contents = self._contents(history)
        tokens_in = tokens_out = 0

        for _ in range(MAX_TOOL_ROUNDS):
            try:
                response = await self._client.aio.models.generate_content(
                    model=model, contents=contents, config=config,
                )
            except genai_errors.APIError as e:
                raise _classify(e) from e
            except httpx.TimeoutException as e:
                raise ProviderError(f"Gemini timeout: {e}", retryable=True) from e
            except Exception as e:
                raise ProviderError(f"Lỗi Gemini không xác định: {e}") from e

            usage = response.usage_metadata
            if usage:
                tokens_in += usage.prompt_token_count or 0
                tokens_out += usage.candidates_token_count or 0

            candidate = response.candidates[0] if response.candidates else None
            parts = list(candidate.content.parts) if candidate and candidate.content else []
            function_calls = [p for p in parts if p.function_call and p.function_call.name]

            if function_calls:
                contents.append(candidate.content)          # lượt "model" gọi tool
                responses = []
                for part in function_calls:
                    call = part.function_call
                    args = dict(call.args or {})
                    log = await execute_tool(call.name, args)
                    responses.append(genai.types.Part(
                        function_response=genai.types.FunctionResponse(
                            name=call.name,
                            response={"result": log.result},
                        )
                    ))
                contents.append(genai.types.Content(role="user", parts=responses))
                continue

            raw = response.text
            if not raw:
                raise ProviderError("Gemini trả về nội dung rỗng")
            reply, expr, open_url = parse_ai_reply(raw)
            return AIResult(reply=reply, post_expression=expr,
                            input_tokens=tokens_in, output_tokens=tokens_out, open_url=open_url)

        return await self._generate_once(model, system_prompt, history, temperature)

    async def _generate_once(self, model, system_prompt, history, temperature) -> AIResult:
        contents = self._contents(history)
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
        reply, expr, open_url = parse_ai_reply(raw)

        usage = response.usage_metadata
        return AIResult(
            reply=reply,
            post_expression=expr,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=(usage.candidates_token_count or 0) if usage else 0,
            open_url=open_url,
        )


def _classify(e: genai_errors.APIError) -> ProviderError:
    """Chỉ 429 và 5xx được thử lại; các lỗi khác (400, 401...) rơi về fallback ngay."""
    code = e.code
    retryable = code == 429 or (isinstance(code, int) and code >= 500)
    return ProviderError(f"Gemini HTTP {code}: {e}", retryable=retryable)