"""Giọng nói: STT (faster-whisper) · TTS (edge-tts) · cấu hình (AI Cube Pha 1)."""
import logging

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response

from app.core.config import get_settings
from app.schemas.voice import STTResponse, TTSRequest, VoiceConfigOut
from app.services import stt, tts

router = APIRouter()
logger = logging.getLogger("app.tts")   # cùng logger với services/tts.py (T3)


@router.get("/voice/config", response_model=VoiceConfigOut)
async def voice_config():
    s = get_settings()
    return VoiceConfigOut(
        silence_timeout_ms=s.silence_timeout_ms,
        stt_language=s.stt_language,
        tts_engine=s.tts_engine,
    )


@router.post("/stt", response_model=STTResponse)
async def speech_to_text(file: UploadFile = File(...)):
    """Nhận file âm thanh → transcript. Không rõ tín hiệu → 400 (mời nói lại, §1)."""
    audio = await file.read()
    try:
        text = await stt.transcribe_audio(audio, file.filename or "")
    except stt.UnclearSpeechError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except stt.STTError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:                     # model lỗi / không tải được
        raise HTTPException(status_code=500, detail=f"STT lỗi: {e}")
    return STTResponse(text=text)


@router.post("/tts")
async def text_to_speech(request: TTSRequest):
    """Đọc text → audio/mpeg. Lỗi engine → 500; frontend vẫn giữ text (§1)."""
    speak_text = tts.clean_for_speech(request.text)
    if not speak_text:
        raise HTTPException(status_code=422, detail="Không có nội dung để đọc")
    try:
        audio = await tts.synthesize(speak_text)
    except tts.TTSError as e:
        # Log độ dài + lý do (không log full text — câu trả lời có thể riêng tư)
        logger.error("POST /api/tts thất bại (%d ký tự): %s", len(request.text), e)
        raise HTTPException(status_code=500, detail=str(e))
    return Response(content=audio, media_type="audio/mpeg")
