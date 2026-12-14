"""Text-to-Speech (AI Cube Pha 1 — §1).

Interface chung để đổi engine (edge-tts hiện tại; Piper offline thay sau)
mà không đụng caller. Lỗi engine → ném TTSError; caller vẫn giữ text trên màn hình.
"""
import asyncio
import logging
import re
from abc import ABC, abstractmethod

from app.core.config import get_settings

logger = logging.getLogger("app.tts")


class TTSError(Exception):
    """Lỗi tổng hợp giọng nói."""


class TTSEngine(ABC):
    @abstractmethod
    async def synth(self, text: str) -> bytes:
        """Trả về bytes âm thanh (mp3)."""


_engine: TTSEngine | None = None

# Retry cho edge-tts (T1): thử tối đa 3 lần, chờ 0.5s → 1s giữa các lần.
# Test monkeypatch về (0, 0) cho nhanh.
_RETRY_DELAYS = (0.5, 1.0)

# T2: chia text dài thành chunk ≤300 ký tự — stream ngắn → giảm exposure lỗi
# giữa chừng; lỗi chunk chỉ mất phần audio của chunk đó (retry trong chunk).
_CHUNK_CHARS = 300
_SENT_END = ".!?;"          # dấu kết câu (VN/EN)


def split_for_tts(text: str, max_chars: int = _CHUNK_CHARS) -> list[str]:
    """Chia text thành các đoạn ≤ max_chars, cắt theo ranh câu khi có thể."""
    sentences = [s.strip() for s in re.split(rf"(?<=[{_SENT_END}])\s+", text) if s.strip()]
    parts: list[str] = []
    cur = ""
    for s in sentences:
        while len(s) > max_chars:               # câu quá dài → hard-split theo ký tự
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(s[:max_chars])
            s = s[max_chars:].strip()
        if cur and len(cur) + 1 + len(s) > max_chars:
            parts.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip() if cur else s
    if cur:
        parts.append(cur)
    return parts


class EdgeTTSEngine(TTSEngine):
    """edge-tts — cần mạng (§1 gợi ý); voice lấy từ Settings.

    T1: mỗi lần thử có timeout + tối đa 3 lần thử (Communicate mới mỗi lần).
    T2: text chia chunk; chunk đầu lỗi → TTSError (→500); chunk sau lỗi →
    trả audio một phần (vẫn còn giọng) thay vì 500.
    """

    def __init__(self, voice: str):
        self._voice = voice

    async def synth(self, text: str) -> bytes:
        import edge_tts

        timeout = get_settings().tts_timeout_seconds
        pieces = split_for_tts(text)
        parts: list[bytes] = []
        for i, piece in enumerate(pieces):
            try:
                parts.append(await self._attempt_with_retry(edge_tts, piece, timeout))
            except TTSError:
                if i == 0:
                    raise                       # chunk đầu lỗi → 500 (không có gì để đọc)
                logger.warning(
                    "edge-tts lỗi chunk %d/%d — trả audio một phần", i + 1, len(pieces)
                )
                break
        if not parts:
            raise TTSError("edge-tts trả về âm thanh rỗng")
        return b"".join(parts)

    async def _attempt_with_retry(self, edge_tts, text: str, timeout: float) -> bytes:
        last: TTSError | None = None
        for attempt in range(3):
            try:
                communicate = edge_tts.Communicate(text, voice=self._voice)
                return await asyncio.wait_for(
                    self._stream(communicate), timeout=timeout
                )
            except TimeoutError as e:           # asyncio.TimeoutError is TimeoutError
                last = TTSError(f"edge-tts timeout: {e}")
            except TTSError as e:
                last = e
            except Exception as e:
                last = TTSError(f"edge-tts lỗi: {e}")
            if attempt < 2:
                await asyncio.sleep(_RETRY_DELAYS[attempt])
        raise last                              # type: ignore[misc]  # luôn có last

    @staticmethod
    async def _stream(communicate) -> bytes:
        chunks = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        if not chunks:
            raise TTSError("edge-tts trả về âm thanh rỗng")
        return b"".join(chunks)


def get_engine() -> TTSEngine:
    """Singleton theo Settings.tts_engine (test monkeypatch hàm này)."""
    global _engine
    if _engine is None:
        settings = get_settings()
        if settings.tts_engine == "edge":
            _engine = EdgeTTSEngine(settings.tts_voice)
        else:
            # Piper chưa cài — lỗi rõ ràng thay vì im lặng (§1: TTS lỗi → text vẫn hiện)
            raise TTSError(
                f"TTS engine '{settings.tts_engine}' chưa được hỗ trợ "
                "(đặt TTS_ENGINE=edge trong .env)"
            )
    return _engine


async def synthesize(text: str) -> bytes:
    if not text or not text.strip():
        raise TTSError("Chuỗi rỗng")
    engine = get_engine()
    return await engine.synth(text.strip())


# ---------------------------------------------------------------------------
# Làm sạch văn bản trước khi đọc (§1: không đọc Markdown / URL dài / code)
# ---------------------------------------------------------------------------

_URL_RE = re.compile(r"https?://\S+|www\.\S+")
_CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_MD_SYMBOL_RE = re.compile(r"[*_#~|>]+")
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")     # [text](url) → text


def clean_for_speech(text: str, max_chars: int | None = None) -> str:
    """Bỏ Markdown/URL/code; dài quá max_chars thì cắt ở ranh câu (đọc tóm tắt)."""
    settings = get_settings()
    limit = max_chars if max_chars is not None else settings.tts_max_chars

    out = _CODE_BLOCK_RE.sub(" ", text)
    out = _MD_LINK_RE.sub(r"\1", out)
    out = _URL_RE.sub(" ", out)
    out = _INLINE_CODE_RE.sub(" ", out)
    out = _MD_SYMBOL_RE.sub(" ", out)
    out = re.sub(r"\s+", " ", out).strip()

    if limit and len(out) > limit:
        cut = out[:limit]
        # cắt ở ranh câu gần nhất để khỏi ngắt cụm
        for sep in (". ", "! ", "? ", "; ", ", "):
            idx = cut.rfind(sep)
            if idx >= int(limit * 0.6):
                cut = cut[: idx + 1]
                break
        out = cut.rstrip() + " …"
    return out
