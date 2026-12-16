"""WP-02 — AgentLoop: điều phối model ↔ tools trong 1 lượt, ghi run_events.

Port pattern từ Mika `core/agent/AgentLoop.kt` (rút gọn cho Curb):
- Sở hữu `asyncio.timeout` + `ReplyExtractor` (chuyển từ chat_service).
- Yield delta visible cho client; kết thúc bằng event NỘI BỘ `loop_end`
  mang theo LoopOutcome — chat_service không gửi event này ra ngoài.
- Lỗi (timeout/provider) nằm trong outcome, KHÔNG raise — chat_service áp
  policy fallback/partial như cũ.
"""
import asyncio
import logging
from dataclasses import dataclass
from typing import Any, AsyncIterator, Awaitable, Callable

from app.services.agent.recorder import RunRecorder
from app.services.providers.base import AIResult, ProviderError, ReplyExtractor

logger = logging.getLogger("app.agent")


@dataclass
class LoopOutcome:
    result: AIResult | None = None
    error: ProviderError | None = None
    emitted: str = ""          # text visible đã stream (cho partial-finalize)


class AgentLoop:
    """Instance per turn (stateful — chứa recorder/seq)."""

    def __init__(self, recorder: RunRecorder):
        self._rec = recorder

    async def run(
        self,
        *,
        provider: Any,
        model_name: str,
        system_prompt: str,
        history: list[dict[str, str]],
        temperature: float,
        tools: list[dict],
        execute_tool: Callable[[str, dict], Awaitable[Any]],
        total_timeout: float,
    ) -> AsyncIterator[dict]:
        extractor = ReplyExtractor()
        self._rec.record("meta", {"model": model_name})
        result: AIResult | None = None
        error: ProviderError | None = None

        try:
            # Trần TỔNG 1 lượt (retry × tool rounds có thể chạm hàng phút)
            async with asyncio.timeout(total_timeout):
                async for chunk in provider.generate_stream(
                    model_name, system_prompt, history, temperature,
                    tools=tools, execute_tool=execute_tool,
                ):
                    if chunk.delta:
                        visible = extractor.feed(chunk.delta)
                        if visible:
                            self._rec.record("delta", {"text": visible})
                            yield {"type": "delta", "text": visible}
                    if chunk.result is not None:
                        result = chunk.result
            if result is None:
                raise ProviderError("AI không trả về kết quả")
        except TimeoutError:
            error = ProviderError(
                f"AI quá thời gian chờ ({total_timeout:g}s)", retryable=False
            )
        except ProviderError as e:
            error = e
        # CancelledError không bị bắt ở đây — propagate về chat_service persist partial

        if error is not None:
            self._rec.record("error", {"message": str(error)})
            logger.debug("run %s lỗi: %s", self._rec.run_id, error)

        yield {
            "type": "loop_end",
            "outcome": LoopOutcome(result=result, error=error, emitted=extractor.emitted),
        }
