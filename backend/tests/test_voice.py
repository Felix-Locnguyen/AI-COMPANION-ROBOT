"""AI Cube Pha 1 — STT/TTS (engine fake, không mạng/không mic), cấu hình,
input_source, thời điểm trong system prompt."""
import logging
import sys
import types
from datetime import datetime

import pytest
from sqlalchemy import select

from app.core.config import get_settings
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


def test_tts_loi_engine_500_text_van_duoc_hien_ngoai(client, monkeypatch, caplog):
    monkeypatch.setattr(
        tts_service, "get_engine",
        lambda: FakeTTSEngine(error=tts_service.TTSError("mạng lỗi")),
    )
    with caplog.at_level(logging.ERROR, logger="app.tts"):
        res = client.post("/api/tts", json={"text": "hello"})
    assert res.status_code == 500
    assert "mạng lỗi" in res.json()["detail"]
    # T3: lỗi TTS phải được LOG để chẩn đoán sau (không chỉ trả 500)
    assert any("POST /api/tts thất bại" in r.getMessage() for r in caplog.records)


def test_tts_text_rong_422(client, monkeypatch):
    monkeypatch.setattr(tts_service, "get_engine", lambda: FakeTTSEngine())
    res = client.post("/api/tts", json={"text": "   "})
    assert res.status_code == 422


# ---------- EdgeTTSEngine: T1 timeout/retry · T2 chunking (không mạng) ----------

def _make_edge_tts(modes, audio=b"MP3"):
    """Giả module edge_tts: modes theo thứ tự từng lần Construct Communicate;
    mode cuối lặp lại. 'ok' → audio, 'raise' → lỗi mạng, 'hang' → treo."""
    state = {"texts": []}

    class _Communicate:
        def __init__(self, text, voice=None):
            self._text = text
            state["texts"].append(text)

        async def stream(self):
            mode = modes[min(len(state["texts"]) - 1, len(modes) - 1)]
            if mode == "raise":
                raise RuntimeError("mạng sập")
            if mode == "hang":
                import asyncio
                await asyncio.sleep(30)         # wait_for phải cắt
            yield {"type": "audio", "data": audio}

    mod = types.SimpleNamespace(Communicate=_Communicate, state=state)
    return mod


def _inject_edge_tts(monkeypatch, modes, audio=b"MP3"):
    mod = _make_edge_tts(modes, audio)
    monkeypatch.setitem(sys.modules, "edge_tts", mod)
    monkeypatch.setattr(tts_service, "_RETRY_DELAYS", (0, 0))   # test không chờ
    return mod


@pytest.mark.asyncio
async def test_edge_tts_retry_rtoi_thanh_cong(monkeypatch):
    """Lỗi mạng lần 1 → thử lại lần 2 thành công (T1)."""
    mod = _inject_edge_tts(monkeypatch, ["raise", "ok"])
    engine = tts_service.EdgeTTSEngine("vi-VN-Test")

    result = await engine.synth("Xin chào.")
    assert result == b"MP3"
    assert len(mod.state["texts"]) == 2         # đúng 2 lần thử


@pytest.mark.asyncio
async def test_edge_tts_luon_that_bai_nem_ttser(monkeypatch):
    """3 lần thử đều lỗi → TTSError (→500), không treo vô hạn (T1)."""
    _inject_edge_tts(monkeypatch, ["raise"])
    engine = tts_service.EdgeTTSEngine("vi-VN-Test")

    with pytest.raises(tts_service.TTSError) as exc:
        await engine.synth("hello")
    assert "mạng sập" in str(exc.value)


@pytest.mark.asyncio
async def test_edge_tts_timeout_nem_ttser(monkeypatch):
    """Stream treo quá tts_timeout_seconds → TTSError sau 3 lần thử (T1)."""
    _inject_edge_tts(monkeypatch, ["hang"])
    settings = get_settings().model_copy(update={"tts_timeout_seconds": 0.05})
    monkeypatch.setattr(tts_service, "get_settings", lambda: settings)
    engine = tts_service.EdgeTTSEngine("vi-VN-Test")

    with pytest.raises(tts_service.TTSError) as exc:
        await engine.synth("hello")
    assert "timeout" in str(exc.value)


def test_split_for_tts():
    """T2: câu ngắn được GÓI ≤300; vượt limit thì cắt ở ranh câu; không dấu → hard-split."""
    # Câu ngắn → gói chung 1 phần
    parts = tts_service.split_for_tts("Câu một. Câu hai! Câu ba; Câu bốn?")
    assert parts == ["Câu một. Câu hai! Câu ba; Câu bốn?"]

    # Nhiều câu dài → cắt theo ranh câu khi vượt max_chars
    long_text = "Đây là câu rất dài chứa nhiều thông tin. " * 12
    parts = tts_service.split_for_tts(long_text)
    assert len(parts) > 1
    assert all(len(p) <= 300 for p in parts)
    assert all(p.endswith(".") for p in parts)      # cắt ở ranh câu

    # Không dấu kết câu → hard-split theo ký tự
    long_no_punct = "x" * 400
    parts = tts_service.split_for_tts(long_no_punct)
    assert all(len(p) <= 300 for p in parts)
    assert "".join(parts) == long_no_punct


@pytest.mark.asyncio
async def test_tts_chunk_sau_that_bai_tra_audio_mot_phan(monkeypatch, caplog):
    """Chunk 2 lỗi (sau retry) → trả audio chunk 1 + warning, KHÔNG 500 (T2)."""
    monkeypatch.setattr(
        tts_service, "split_for_tts", lambda text, max_chars=300: ["AAA", "BBB"]
    )
    mod = _inject_edge_tts(monkeypatch, ["ok", "raise"])
    engine = tts_service.EdgeTTSEngine("vi-VN-Test")

    with caplog.at_level(logging.WARNING, logger="app.tts"):
        result = await engine.synth("nội dung")
    assert result == b"MP3"                     # chỉ chunk 1
    assert len(mod.state["texts"]) == 1 + 3     # chunk1 ×1 + chunk2 ×3 lần thử
    assert any("một phần" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_tts_chunk_dau_that_bai_nem_ttser(monkeypatch):
    """Chunk ĐẦU lỗi → không có gì để đọc → TTSError (→500)."""
    monkeypatch.setattr(
        tts_service, "split_for_tts", lambda text, max_chars=300: ["AAA", "BBB"]
    )
    _inject_edge_tts(monkeypatch, ["raise"])
    engine = tts_service.EdgeTTSEngine("vi-VN-Test")

    with pytest.raises(tts_service.TTSError):
        await engine.synth("nội dung")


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
