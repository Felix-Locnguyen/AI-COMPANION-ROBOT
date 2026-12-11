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


class EdgeTTSEngine(TTSEngine):
    """edge-tts — cần mạng (§1 gợi ý); voice lấy từ Settings."""

    def __init__(self, voice: str):
        self._voice = voice

    async def synth(self, text: str) -> bytes:
        import edge_tts

        try:
            communicate = edge_tts.Communicate(text, voice=self._voice)
            chunks = []
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    chunks.append(chunk["data"])
        except Exception as e:
            raise TTSError(f"edge-tts lỗi: {e}") from e
        if not chunks:
            raise TTSError("edge-tts trả về âm thanh rỗng")
        return b"".join(chunks)


_engine: TTSEngine | None = None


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
