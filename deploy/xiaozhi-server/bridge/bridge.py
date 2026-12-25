"""Bridge: frontend NDJSON chat API → xiaozhi WS text-inject (listen/detect).

- POST /chat/stream  : hợp đồng NDJSON ({type:delta}* + {type:audio_chunk}* → {type:done,data})
- PATCH /api/conversations/*/settings : proxy sang Curb (GĐ4.5 — set_model ghi
  users.active_model_id, gateway /v1 đọc cột này → Đổi Não tức thì).
- Các endpoint khác  : proxy sang backend cũ (models/providers/keys) cho dropdown "Đổi Não".

Mỗi conversation_id = 1 WS connection riêng → ngữ cảnh hội thoại nằm trong
ConnectionHandler của xiaozhi (giống thiết bị thật).
shortcut: không GC worker (một người dùng, vài session) — thêm nếu đa người dùng.
"""
import asyncio
import base64
import json
import logging
import os
import re
import time
import uuid

from aiohttp import ClientSession, WSMsgType, web

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bridge")

WS_URL = os.environ.get("XIAOZHI_WS_URL", "ws://127.0.0.1:8000/xiaozhi/v1/")
OLD_BACKEND = os.environ.get("OLD_BACKEND_URL", "http://127.0.0.1:8001").rstrip("/")
PORT = int(os.environ.get("BRIDGE_PORT", "8010"))
TURN_TIMEOUT = float(os.environ.get("TURN_TIMEOUT", "90"))
# GĐ9: TTS local (tts_server) — bridge tự tách câu từ llm_delta, stream audio_chunk
TTS_URL = os.environ.get("TTS_URL", "http://host.docker.internal:8021/tts")
TTS_TIMEOUT = float(os.environ.get("TTS_TIMEOUT", "15"))
FALLBACK_REPLY = "Xin lỗi, mình gặp chút trục trặc — thử lại giúp mình nhé."

HELLO = {
    "type": "hello",
    "version": 1,
    "features": {},  # không quảng bá MCP — web chat không có client MCP
    "transport": "websocket",
    "audio_params": {"format": "opus", "sample_rate": 16000, "channels": 1, "frame_duration": 60},
}

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
}


def _cors(resp):
    for k, v in CORS.items():
        resp.headers[k] = v
    return resp


_URL_RE = re.compile(r"https?://\S+|www\.\S+")
_MD_RE = re.compile(r"[*_`#>]+")


def _clean_for_speech(text: str) -> str:
    """Bỏ markdown/URL/ký hiệu lạ trước khi đưa vào TTS (giữ dấu câu + tiếng Việt)."""
    text = _URL_RE.sub(" ", text)
    text = _MD_RE.sub("", text)
    text = re.sub(r"[^\w\s.,;:!?…%'\"()\-]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


class SentenceSplitter:
    """Tách text stream thành câu đọc được: câu đầu tách sớm ở dấu phẩy,
    câu sau tách ở dấu kết câu; số thập phân 131,5 / 999.9 không bị cắt."""

    _END = ".!?…\n"
    _SOFT = ",;:!?…\n."

    def __init__(self):
        self.buf = ""
        self.first = True

    def push(self, piece: str) -> list[str]:
        self.buf += piece
        out = []
        while True:
            idx = self._boundary()
            if idx is None:
                break
            chunk, self.buf = self.buf[:idx].strip(), self.buf[idx:]
            self.first = False
            if chunk:
                out.append(chunk)
        return out

    def flush(self) -> list[str]:
        rest, self.buf = self.buf.strip(), ""
        self.first = False
        return [rest] if rest else []

    def _boundary(self) -> int | None:
        b = self.buf
        min_len = 12 if self.first else 20
        if len(b) < min_len:
            return None
        marks = self._SOFT if self.first else self._END
        for i in range(min_len - 1, len(b)):
            ch = b[i]
            if ch not in marks:
                continue
            if ch in ",." and i > 0 and i + 1 < len(b) and b[i - 1].isdigit() and b[i + 1].isdigit():
                continue
            if ch in self._END and ch != "\n" and i + 1 < len(b) and not b[i + 1].isspace():
                continue
            return i + 1
        if len(b) > 220:  # shortcut: câu quá dài cắt tại khoảng trắng gần 220 ký tự
            cut = b.rfind(" ", 0, 220)
            return cut if cut > 40 else 220
        return None


async def _wav_to_mp3(wav: bytes) -> bytes | None:
    """WAV (Piper 22.05k mono) → MP3 48kbps 24k mono qua ffmpeg (nhẹ để stream)."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-f", "wav", "-i", "pipe:0",
            "-f", "mp3", "-b:a", "48k", "-ar", "24000", "-ac", "1", "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, err = await proc.communicate(wav)
        if proc.returncode != 0:
            log.warning("ffmpeg mp3 fail rc=%s: %s", proc.returncode, err[:200])
            return None
        return out or None
    except Exception:
        log.exception("ffmpeg mp3 lỗi — fallback WAV")
        return None


async def _tts_synth(sentence: str) -> bytes | None:
    """Gọi tts_server local; retry 1 lần để không mất câu ('phải nói hết')."""
    for attempt in (1, 2):
        try:
            async with _session.post(TTS_URL, json={"text": sentence}, timeout=TTS_TIMEOUT) as r:
                if r.status == 200:
                    return await r.read()
                log.warning("TTS HTTP %s câu %r: %s", r.status, sentence[:40], (await r.text())[:120])
        except Exception as e:
            log.warning("TTS lỗi lần %s: %s", attempt, e)
        if attempt == 1:
            await asyncio.sleep(0.15)
    log.error("TTS thất bại, bỏ câu: %r", sentence[:80])
    return None


class Worker:
    """Một kết nối WS xiaozhi cho 1 conversation — serialize từng lượt chat."""

    def __init__(self, session: ClientSession, conv_id: str):
        self.session = session
        self.conv_id = conv_id
        self.ws = None
        self.lock = asyncio.Lock()

    async def _ensure_connected(self):
        if self.ws is not None and not self.ws.closed:
            return
        url = f"{WS_URL}?device-id=web-{self.conv_id}"
        # aiohttp ≥3.14: không còn open_timeout — giới hạn bằng wait_for ở hello dưới
        self.ws = await self.session.ws_connect(url, heartbeat=30)
        await self.ws.send_json(HELLO)
        msg = await asyncio.wait_for(self.ws.receive(), timeout=10)
        if msg.type != WSMsgType.TEXT or json.loads(msg.data).get("type") != "hello":
            raise RuntimeError(f"hello handshake thất bại: {msg.type}")

    async def run_turn(self, text: str, on_delta, on_chunk):
        """Gửi text → (reply, emotion). on_delta(piece), on_chunk(b64, mime) — async."""
        async with self.lock:
            await self._ensure_connected()
            t_stt = t_delta = t_audio = None
            await self.ws.send_json(
                {"type": "listen", "state": "detect", "mode": "manual", "text": text}
            )
            parts, emotion = [], "idle"
            splitter = SentenceSplitter()
            tts_q: asyncio.Queue[str | None] = asyncio.Queue()
            chunks = 0

            async def tts_worker():
                nonlocal chunks, t_audio
                while True:
                    sentence = await tts_q.get()
                    if sentence is None:
                        return
                    cleaned = _clean_for_speech(sentence)
                    if not re.search(r"\w", cleaned):
                        continue
                    wav = await _tts_synth(cleaned)
                    if not wav:
                        continue
                    mp3 = await _wav_to_mp3(wav)
                    data = mp3 or wav
                    mime = "audio/mpeg" if mp3 else "audio/wav"
                    if t_audio is None:
                        t_audio = time.monotonic()
                    chunks += 1
                    await on_chunk(base64.b64encode(data).decode(), mime)

            tts_task = asyncio.create_task(tts_worker())
            llm_done = False
            deadline = time.monotonic() + TURN_TIMEOUT
            try:
                while not llm_done:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:  # shortcut: lượt quá TURN_TIMEOUT → chốt text đã có
                        break
                    try:
                        msg = await asyncio.wait_for(self.ws.receive(), timeout=remaining)
                    except asyncio.TimeoutError:
                        break
                    if msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR):
                        self.ws = None  # server đóng (idle end_prompt) → lần sau nối lại
                        break
                    if msg.type != WSMsgType.TEXT:
                        continue  # web đã no-op TTS phía xiaozhi; bỏ binary/tts
                    try:
                        d = json.loads(msg.data)
                    except ValueError:
                        continue
                    t = d.get("type")
                    if t == "llm_delta":
                        piece = d.get("text") or ""
                        if piece:
                            if t_delta is None:
                                t_delta = time.monotonic()
                            parts.append(piece)
                            await on_delta(piece)
                            for s in splitter.push(piece):
                                tts_q.put_nowait(s)
                    elif t == "llm_done":
                        llm_done = True
                    elif t == "llm" and d.get("emotion"):
                        emotion = d["emotion"]
                    elif t == "stt":
                        # ASR-end echo — text-inject path gần như tức thì → asr→delta ≈ LLM TTFT
                        t_stt = time.monotonic()
                for s in splitter.flush():
                    tts_q.put_nowait(s)
                tts_q.put_nowait(None)
                await tts_task
            finally:
                if not tts_task.done():
                    tts_task.cancel()
            reply = "".join(parts) or FALLBACK_REPLY

            def _ms(a, b):
                return "-" if a is None or b is None else f"{int((b - a) * 1000)}ms"
            log.info("turn conv=%s asr→delta=%s audio_first=%s chunks=%d",
                     self.conv_id, _ms(t_stt, t_delta), _ms(t_delta, t_audio), chunks)
            return reply, emotion


workers: dict[str, Worker] = {}
_session: ClientSession | None = None


async def chat_stream(request: web.Request) -> web.StreamResponse:
    body = await request.json()
    text = (body.get("message") or "").strip()
    if not text:
        return _cors(web.json_response({"detail": "Message trống"}, status=400))

    conv = body.get("conversation_id")
    conv_key = str(conv) if conv else uuid.uuid4().hex[:12]
    worker = workers.get(conv_key)
    if worker is None:
        worker = workers[conv_key] = Worker(_session, conv_key)

    resp = _cors(
        web.StreamResponse(
            headers={"Content-Type": "application/x-ndjson", "Cache-Control": "no-cache"}
        )
    )
    await resp.prepare(request)

    emit_lock = asyncio.Lock()

    async def emit(obj):
        # aiohttp 3.14: StreamResponse.write là coroutine; lock giữ dòng NDJSON không xen nhau
        async with emit_lock:
            await resp.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())

    state = {"started": False, "text": ""}

    async def on_delta(piece):
        state["started"] = True
        state["text"] += piece
        await emit({"type": "delta", "text": piece})

    async def on_chunk(b64, mime):
        await emit({"type": "audio_chunk", "mime": mime, "data": b64})

    try:
        reply, emotion = await worker.run_turn(text, on_delta=on_delta, on_chunk=on_chunk)
        await emit(
            {
                "type": "done",
                "data": {
                    "conversation_id": conv_key,
                    "message_id": uuid.uuid4().hex[:12],
                    "reply": reply,
                    "postExpression": emotion,
                    "source": "ai",
                    "sources": [],
                    "openUrl": None,
                },
            }
        )
    except Exception as e:  # handshake/WS lỗi → xong stream bằng fallback nếu chưa có done
        log.exception("chat_stream lỗi")
        reply = state["text"] or FALLBACK_REPLY
        if not state["started"]:
            await emit({"type": "delta", "text": reply})
        await emit(
            {
                "type": "done",
                "data": {
                    "conversation_id": conv_key,
                    "message_id": uuid.uuid4().hex[:12],
                    "reply": reply,
                    "postExpression": "idle",
                    "source": "ai",
                    "sources": [],
                    "openUrl": None,
                },
            }
        )
    await resp.write_eof()
    return resp


async def proxy(request: web.Request) -> web.StreamResponse:
    url = OLD_BACKEND + request.path_qs
    data = await request.read()
    headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in ("host", "content-length", "connection")
    }
    async with _session.request(
        request.method, url, headers=headers, data=data, auto_decompress=False
    ) as up:
        resp = _cors(web.StreamResponse(status=up.status))
        for k, v in up.headers.items():
            if k.lower() in ("transfer-encoding", "content-length", "connection"):
                continue
            resp.headers[k] = v
        await resp.prepare(request)
        async for chunk in up.content.iter_chunked(65536):
            await resp.write(chunk)
    await resp.write_eof()
    return resp


async def options_preflight(request: web.Request) -> web.Response:
    return _cors(web.Response(status=204))


async def on_startup(app: web.Application):
    global _session
    _session = ClientSession()


async def on_cleanup(app: web.Application):
    await _session.close()


def build_app() -> web.Application:
    app = web.Application()
    app.router.add_post("/chat/stream", chat_stream)
    # frontend gọi /api/chat/stream — alias để catch-all proxy không nuốt route sang Curb
    app.router.add_post("/api/chat/stream", chat_stream)
    # GĐ4.5: PATCH settings → proxy Curb (set_model ghi users.active_model_id cho gateway /v1)
    app.router.add_patch("/api/conversations/{conv}/settings", proxy)
    app.router.add_route("OPTIONS", "/{tail:.*}", options_preflight)
    app.router.add_route("*", "/{tail:.*}", proxy)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


if __name__ == "__main__":
    log.info("bridge lên cổng %s → ws=%s backend=%s", PORT, WS_URL, OLD_BACKEND)
    web.run_app(build_app(), host="0.0.0.0", port=PORT, print=None)
