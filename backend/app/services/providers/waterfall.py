"""Waterfall model (WP-03) — thử provider/key lần lượt khi lỗi.

Duck-type như provider (AgentLoop gọi `generate_stream(...)` không đổi):
1. Primary (conversation hiện tại): xoay CÁC KEY khi 429/401 (KeyPool).
2. Fallback từ MODEL_FALLBACKS (vd `ollama/qwen3:8b,gemini/gemini-3.5-flash` —
   G5: ưu tiên model rẻ/free).
3. Lỗi server (5xx/timeout) → CircuitBreaker theo provider name; circuit open
   → bỏ qua provider đó (AC1). Mọi key/provider đều thử xong → ném lỗi cuối
   (chat_service fallback như cũ).

Failover CHỈ khi chưa yield chunk nào (text đã gửi cho client thì không đổi
nguồn giữa chừng — chat_service partial policy xử lý).
"""
import logging
from typing import Any, AsyncIterator

from app.core.config import get_settings
from app.core.crypto import KeyCryptoError
from app.services.providers import factory
from app.services.providers.base import AIStreamChunk, ProviderError
from app.services.providers.circuit import get_breaker
from app.services.providers.errors import classify_error
from app.services.providers.keypool import get_key_pool

logger = logging.getLogger("app.providers")


def _parse_fallbacks(raw: str) -> list[tuple[str, str]]:
    """'ollama/qwen3:8b,gemini/gemini-3.5-flash' → [(name, model), …]"""
    out: list[tuple[str, str]] = []
    for item in raw.split(","):
        item = item.strip()
        if not item or "/" not in item:
            continue
        name, model = item.split("/", 1)
        if name.strip() and model.strip():
            out.append((name.strip(), model.strip()))
    return out


class Waterfall:
    def __init__(
        self,
        *,
        db,
        user,
        primary_name: str,
        primary_key: str | None,
        breaker=None,
        pool=None,
        fallbacks: list[tuple[str, str]] | None = None,   # test inject được
    ):
        self._db = db
        self._user = user
        self._primary_name = primary_name
        self._primary_key = primary_key
        self._breaker = breaker or get_breaker()
        self._pool = pool or get_key_pool()
        if fallbacks is not None:
            self._fallbacks = fallbacks
        else:
            self._fallbacks = _parse_fallbacks(get_settings().model_fallbacks)
        # key phụ từ config (GROQ_API_KEYS=key1,key2 …)
        s = get_settings()
        for pname, csv in (("openai", s.openai_api_keys),
                           ("groq", s.groq_api_keys),
                           ("gemini", s.gemini_api_keys)):
            self._pool.register(pname, [k.strip() for k in csv.split(",") if k.strip()])

    # ------------------------------------------------------------------
    async def generate_stream(
        self,
        model: str,
        system_prompt: str,
        history: list[dict[str, str]],
        temperature: float,
        tools: list[dict] | None = None,
        execute_tool=None,
    ) -> AsyncIterator[AIStreamChunk]:
        """Như AIProvider.generate_stream — `model` = primary model của lượt."""
        last_err: Exception | None = None

        # ---- Phase 1: primary — xoay key khi 429/401 ----
        registered = self._pool.keys_for(self._primary_name, self._primary_key)
        if registered:
            keys: list[str | None] = [
                k for k in registered
                if self._pool.is_usable(self._primary_name, k)
            ]                                           # đang cooldown/hết → bỏ
        elif factory.is_configured(self._primary_name, self._primary_key):
            keys = [self._primary_key]                  # provider không cần key (ollama)
        else:
            keys = []
            last_err = ProviderError(f"Thiếu API key cho {self._primary_name}")
        for key in keys:
            if not self._breaker.allow(self._primary_name):
                break                                   # circuit open → sang fallback
            outcome = await self._pull_first(
                self._primary_name, key, model,
                system_prompt, history, temperature, tools, execute_tool,
            )
            if isinstance(outcome, Exception):
                last_err = outcome
                action = self._on_error(self._primary_name, key, outcome)
                if action == "next_key":
                    continue
                break                                   # next_provider / circuit
            gen, first = outcome
            if first is None:
                last_err = ProviderError("AI không trả về kết quả")
                self._breaker.record_failure(self._primary_name)
                break
            async for chunk in self._pump(gen, first, self._primary_name):
                yield chunk
            self._success(self._primary_name, key, model)
            return

        # ---- Phase 2: fallbacks theo MODEL_FALLBACKS ----
        for fname, fmodel in self._fallbacks:
            if fname == self._primary_name:
                continue
            if not self._breaker.allow(fname):
                logger.info("waterfall: bỏ %s (circuit open)", fname)
                continue
            fkey = self._resolve_key(fname)
            if not factory.is_configured(fname, fkey):
                continue
            outcome = await self._pull_first(
                fname, fkey, fmodel,
                system_prompt, history, temperature, tools, execute_tool,
            )
            if isinstance(outcome, Exception):
                last_err = outcome
                self._on_error(fname, fkey, outcome)
                continue
            gen, first = outcome
            if first is None:
                last_err = ProviderError("AI không trả về kết quả")
                self._breaker.record_failure(fname)
                continue
            async for chunk in self._pump(gen, first, fname):
                yield chunk
            self._success(fname, fkey, fmodel)
            return

        raise last_err or ProviderError("Không còn provider nào khả dụng")

    # ------------------------------------------------------------------
    async def _pull_first(self, name, key, model, system_prompt, history,
                          temperature, tools, execute_tool):
        """Tạo gen + lấy chunk đầu. Trả (gen, first) hoặc Exception (failover)."""
        try:
            provider = factory.get_provider(name, api_key=key)
            gen = provider.generate_stream(
                model, system_prompt, history, temperature,
                tools=tools, execute_tool=execute_tool,
            )
            first = await gen.__anext__()
        except StopAsyncIteration:
            return None, None
        except Exception as e:                          # ProviderError + lạ
            return e
        return gen, first

    async def _pump(self, gen, first, name) -> AsyncIterator[AIStreamChunk]:
        yield first
        try:
            async for chunk in gen:
                yield chunk
        except ProviderError as e:
            # đã yield → KHÔNG failover; vẫn ghi nhận lỗi server cho circuit
            if classify_error(e) == "server":
                self._breaker.record_failure(name)
            raise

    def _on_error(self, name: str, key: str | None, err: Exception) -> str:
        """Cập nhật pool/circuit. Trả 'next_key' | 'next_provider'."""
        kind = classify_error(err)
        if key:
            self._pool.report(name, key, kind)
        if kind == "rate_limit" or kind == "auth":
            return "next_key" if key else "next_provider"
        if kind == "server":
            self._breaker.record_failure(name)
        return "next_provider"

    def _success(self, name: str, key: str | None, model: str) -> None:
        self._breaker.record_success(name)
        if key:
            self._pool.report_success(name, key)
        logger.info("waterfall: %s/%s trả lời OK", name, model)   # AC4: log provider dùng

    def _resolve_key(self, name: str) -> str | None:
        try:
            from app.services import key_service
            return key_service.resolve_key(self._db, self._user, name)
        except KeyCryptoError:
            return None
