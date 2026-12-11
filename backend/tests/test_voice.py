"""AI Cube Pha 1 — STT/TTS (engine fake, không mạng/không mic), cấu hình,
input_source, thời điểm trong system prompt."""
from datetime import datetime

from sqlalchemy import select

from app.models import Message
from app.services import stt as stt_service
from app.services import tts as tts_service
from app.services.prompts import build_system_prompt, current_datetime_line
from app.services.stt import STTResult, UnclearSpeechError


class FakeSTTEngine(stt_service.STTEngine):
    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error

    def transcribe(self, audio, filename=""):
        if self._error:
            raise self._error
        return self._result


class FakeTTSEngine(tts_service.TTSEngine):
    def __init__(self, data=b"FAKE_MP3", error=None):
        self._data = data
        self._error = error

    async def synth(self, text):
        if self._error:
            raise self._error
        return self._data


# ---------- STT endpoint ----------

def test_stt_thanh_cong(client, monkeypatch):
    monkeypatch.setattr(
        stt_service, "get_engine",
        lambda: FakeSTTEngine(STTResult("xin chào robot", -0.3)),
    )
    res = client.post("/api/stt", files={"file": ("a.webm", b"RIFFdata", "audio/webm")})
    assert res.status_code == 200
    assert res.json() == {"text": "xin chào robot"}


def test_stt_khong_ro_moi_noi_lai_400(client, monkeypatch):
    """Rỗng hoặc kém rõ → 400 "mời nói lại", không đoán nội dung (§1)."""
    monkeypatch.setattr(
        stt_service, "get_engine",
        lambda: FakeSTTEngine(STTResult("", None)),
    )
    res = client.post("/api/stt", files={"file": ("a.webm", b"xx", "audio/webm")})
    assert res.status_code == 400
    assert "nói lại" in res.json()["detail"]

    monkeypatch.setattr(
        stt_service, "get_engine",
        lambda: FakeSTTEngine(STTResult("ùm ùm", -3.0)),   # dưới 1.5
    )
    res = client.post("/api/stt", files={"file": ("a.webm", b"xx", "audio/webm")})
    assert res.status_code == 400


def test_stt_thieu_file_422(client):
    assert client.post("/api/stt").status_code == 422


def test_stt_file_qua_lon_422(client, monkeypatch):
    settings_bytes = 5 * 1024 * 1024 + 1
    res = client.post(
        "/api/stt", files={"file": ("big.webm", b"x" * settings_bytes, "audio/webm")}
    )
    assert res.status_code == 422
    assert "quá lớn" in res.json()["detail"]


# ---------- TTS endpoint ----------

def test_tts_thanh_cong(client, monkeypatch):
    monkeypatch.setattr(tts_service, "get_engine", lambda: FakeTTSEngine(b"MP3DATA"))
    res = client.post("/api/tts", json={"text": "Xin chào AI Cube"})
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("audio/mpeg")
    assert res.content == b"MP3DATA"


def test_tts_loi_engine_500_text_van_duoc_hien_ngoai(client, monkeypatch):
    monkeypatch.setattr(
        tts_service, "get_engine",
        lambda: FakeTTSEngine(error=tts_service.TTSError("mạng lỗi")),
    )
    res = client.post("/api/tts", json={"text": "hello"})
    assert res.status_code == 500
    assert "mạng lỗi" in res.json()["detail"]


def test_tts_text_rong_422(client, monkeypatch):
    monkeypatch.setattr(tts_service, "get_engine", lambda: FakeTTSEngine())
    res = client.post("/api/tts", json={"text": "   "})
    assert res.status_code == 422


# ---------- làm sạch text trước khi đọc (§1) ----------

def test_clean_for_speech_bo_markdown_url_code():
    raw = (
        "Xem [trang](https://vi.wikipedia.org/wiki/Python) nhé!\n"
        "```python\nprint('secret')\n```\n"
        "Nhập `pip install` rồi mở https://example.com/very/long/path/to/page."
    )
    out = tts_service.clean_for_speech(raw)
    assert "```" not in out
    assert "https://" not in out and "www." not in out
    assert "print('secret')" not in out
    assert "[trang]" not in out and "trang" in out        # link → giữ text
    assert "*" not in out and "`" not in out


def test_clean_for_speech_dai_qua_thi_doc_tom_tat():
    long_text = "Đây là câu một. Đây là câu hai. " * 50
    out = tts_service.clean_for_speech(long_text, max_chars=80)
    assert len(out) <= 85                                  # có dấu "…" cuối
    assert out.endswith("…")


# ---------- voice/config ----------

def test_voice_config(client):
    res = client.get("/api/voice/config")
    assert res.status_code == 200
    data = res.json()
    assert data["silence_timeout_ms"] == 1500
    assert data["stt_language"] == "vi"
    assert data["tts_engine"] == "edge"


# ---------- input_source trên messages (§1) ----------

def test_chat_input_source_voice_va_text(client, fake_ai, db):
    client.post("/api/chat", json={
        "conversation_id": None, "message": "nói", "input_source": "voice",
    })
    client.post("/api/chat", json={
        "conversation_id": None, "message": "gõ",
    })
    users = db.scalars(
        select(Message).where(Message.role == "user").order_by(Message.id)
    ).all()
    assert [m.input_source for m in users] == ["voice", "text"]


def test_chat_input_source_sai_422(client, fake_ai):
    res = client.post("/api/chat", json={
        "conversation_id": None, "message": "hi", "input_source": "telepathy",
    })
    assert res.status_code == 422


# ---------- system prompt: thời điểm hiện tại + danh xưng (§4) ----------

def test_system_prompt_coi_thoi_diem_hien_tai():
    prompt = build_system_prompt(None)
    assert "Thời điểm hiện tại:" in prompt
    now = datetime.now()
    assert f"{now.day:02d}/{now.month:02d}/{now.year}" in prompt
    assert "Thứ" in prompt                                # có tên ngày trong tuần


def test_system_prompt_custom_van_co_thoi_diem():
    prompt = build_system_prompt("Chỉ nói tiếng Anh.")
    assert prompt.startswith("Chỉ nói tiếng Anh.")
    assert "Thời điểm hiện tại:" in prompt


def test_system_prompt_goi_danh_ai_cube():
    assert "AI Cube" in build_system_prompt(None)


def test_current_datetime_line_dinh_dang():
    line = current_datetime_line(datetime(2026, 12, 8, 14, 5))
    assert "14:05" in line
    assert "08/12/2026" in line
    assert "Thứ Ba" in line                               # 2026-12-08 là thứ Ba
