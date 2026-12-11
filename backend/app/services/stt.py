"""Speech-to-Text cục bộ bằng faster-whisper (AI Cube Pha 1 — §1).

Engine nằm sau interface riêng để test dùng fake (không model thật, không mic).
"""
import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.core.config import get_settings

logger = logging.getLogger("app.stt")


class STTError(Exception):
    """Lỗi STT chung."""


class UnclearSpeechError(STTError):
    """Tín hiệu không rõ — mời người dùng nói lại, KHÔNG đoán nội dung (§1)."""


@dataclass
class STTResult:
    text: str
    avg_logprob: float | None = None   # càng gần 0 càng rõ


class STTEngine(ABC):
    @abstractmethod
    def transcribe(self, audio: bytes, filename: str = "") -> STTResult:
        """Đồng bộ — chạy trong thread bởi transcribe_audio()."""


class FasterWhisperEngine(STTEngine):
    """Tải model lazily ở lần gọi đầu (lần đầu ~vài giây)."""

    def __init__(self, model_size: str, language: str):
        self._model_size = model_size
        self._language = language
        self._model = None

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            logger.info("faster-whisper nạp model '%s' (lần đầu)", self._model_size)
            self._model = WhisperModel(
                self._model_size, device="cpu", compute_type="int8"
            )
        return self._model

    def transcribe(self, audio: bytes, filename: str = "") -> STTResult:
        import io

        model = self._get_model()
        segments, info = model.transcribe(
            io.BytesIO(audio),
            language=self._language,
            beam_size=5,
            vad_filter=True,
        )
        texts = []
        logprobs = []
        for segment in segments:
            text = (segment.text or "").strip()
            if text:
                texts.append(text)
            if segment.avg_logprob is not None:
                logprobs.append(segment.avg_logprob)

        avg = sum(logprobs) / len(logprobs) if logprobs else None
        return STTResult(text=" ".join(texts).strip(), avg_logprob=avg)


_engine: STTEngine | None = None


def get_engine() -> STTEngine:
    """Singleton theo Settings (test monkeypatch hàm này)."""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = FasterWhisperEngine(settings.stt_model_size, settings.stt_language)
    return _engine


async def transcribe_audio(audio: bytes, filename: str = "") -> str:
    """Trả transcript; ném UnclearSpeechError nếu không rõ / rỗng (§1)."""
    settings = get_settings()
    if len(audio) > settings.stt_max_bytes:
        raise STTError(
            f"File âm thanh quá lớn (tối đa {settings.stt_max_bytes // (1024 * 1024)} MB)"
        )
    if not audio:
        raise STTError("Không nhận được dữ liệu âm thanh")

    engine = get_engine()
    result = await asyncio.to_thread(engine.transcribe, audio, filename)

    text = (result.text or "").strip()
    if not text:
        raise UnclearSpeechError("Không nghe rõ — mời bạn nói lại.")
    if (
        result.avg_logprob is not None
        and result.avg_logprob < settings.stt_min_avg_logprob
    ):
        logger.info(
            "stt unclear avg_logprob=%.3f < %.3f",
            result.avg_logprob, settings.stt_min_avg_logprob,
        )
        raise UnclearSpeechError("Không nghe rõ — mời bạn nói lại.")
    return text
