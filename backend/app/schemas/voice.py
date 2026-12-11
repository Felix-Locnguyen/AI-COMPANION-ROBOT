from pydantic import BaseModel


class STTResponse(BaseModel):
    text: str


class TTSRequest(BaseModel):
    text: str


class VoiceConfigOut(BaseModel):
    silence_timeout_ms: int      # frontend tự dừng ghi sau ngưỡng im lặng này
    stt_language: str
    tts_engine: str
