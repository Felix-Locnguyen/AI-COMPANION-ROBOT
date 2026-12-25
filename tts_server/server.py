"""TTS local tiếng Việt (Piper ONNX) — POST /tts {text} → audio/wav.

GET /health → {"ok": true}. Chạy nền trên host cho bridge gọi
(http://host.docker.internal:8021/tts). Không gọi mạng ngoài, không rate-limit.
"""
import io
import json
import os
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from piper_tts import PiperVoice

TAG = "[tts]"
MODEL = os.getenv("PIPER_MODEL", os.path.join(os.path.dirname(__file__), "models", "vi_VN-vais1000-medium.onnx"))
MAX_TEXT = 600

_voice = None
_lock = threading.Lock()
# shortcut: synthesize tuần tự (1 lock) — 1 câu ~0.1s, đủ nhanh cho 1 người chat;
# mở pool nhiều PiperVoice nếu cần nhiều phiên đồng thời.
def _load():
    global _voice
    if _voice is None:
        t0 = time.monotonic()
        _voice = PiperVoice.load(MODEL)
        print(f"{TAG} loaded {os.path.basename(MODEL)} in {time.monotonic()-t0:.2f}s", flush=True)
    return _voice


def synthesize(text: str) -> bytes:
    """Text → WAV 22.05kHz mono 16-bit. Lỗi → raise."""
    text = (text or "").strip()
    if not text:
        raise ValueError("text rỗng")
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT]
    buf = io.BytesIO()
    with _lock:
        voice = _load()
        with wave.open(buf, "wb") as w:
            voice.synthesize_wav(text, w)
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print(f"{TAG} {self.address_string()} {fmt % args}", flush=True)

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, b'{"ok": true}', "application/json")
        else:
            self._send(404, b'{"detail": "not found"}', "application/json")

    def do_POST(self):
        if self.path != "/tts":
            self._send(404, b'{"detail": "not found"}', "application/json")
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(n, 100_000)) or b"{}")
            text = str(body.get("text") or "")
            if not text.strip():
                self._send(400, b'{"detail": "text rong"}', "application/json")
                return
            wav = synthesize(text)
            self._send(200, wav, "audio/wav")
        except Exception as e:  # boundary HTTP: báo lỗi rõ cho bridge
            print(f"{TAG} synth error: {e}", flush=True)
            self._send(500, json.dumps({"detail": str(e)[:300]}).encode(), "application/json")


if __name__ == "__main__":
    port = int(os.getenv("TTS_PORT", "8021"))
    print(f"{TAG} nghe cổng {port} model={MODEL}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
