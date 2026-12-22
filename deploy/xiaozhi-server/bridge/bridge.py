"""Bridge: frontend NDJSON chat API → xiaozhi WS text-inject (listen/detect).

- POST /chat/stream  : giữ nguyên hợp đồng NDJSON của frontend
                       ({type:delta}* → {type:done,data}) — parser phía client không đổi.
- PATCH /api/conversations/*/settings : no-op có chủ đích (đổi model là tính năng
  Curb; não xiaozhi cố định ở config) — tránh toast lỗi cho người dùng.
- Các endpoint khác  : proxy sang backend cũ (models/providers/keys) cho dropdown "Đổi Não".

Mỗi conversation_id = 1 WS connection riêng → ngữ cảnh hội thoại nằm trong
ConnectionHandler của xiaozhi (giống thiết bị thật).
shortcut: không GC worker (một người dùng, vài session) — thêm nếu đa người dùng.
"""
import asyncio
import json
import logging
import os
import time
import uuid

from aiohttp import ClientSession, WSMsgType, web

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bridge")

WS_URL = os.environ.get("XIAOZHI_WS_URL", "ws://127.0.0.1:8000/xiaozhi/v1/")
OLD_BACKEND = os.environ.get("OLD_BACKEND_URL", "http://127.0.0.1:8001").rstrip("/")
PORT = int(os.environ.get("BRIDGE_PORT", "8010"))
TURN_TIMEOUT = float(os.environ.get("TURN_TIMEOUT", "90"))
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

    async def run_turn(self, text: str, on_delta):
        """Gửi text → trả (reply, emotion). on_delta(sentence_text) — có thể async."""
        async with self.lock:
            await self._ensure_connected()
            await self.ws.send_json(
                {"type": "listen", "state": "detect", "mode": "manual", "text": text}
            )
            parts, emotion, reply = [], "idle", None
            deadline = time.monotonic() + TURN_TIMEOUT
            while time.monotonic() < deadline:
                remaining = max(0.1, deadline - time.monotonic())
                try:
                    msg = await asyncio.wait_for(self.ws.receive(), timeout=remaining)
                except asyncio.TimeoutError:
                    break
                if msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR):
                    self.ws = None  # server đóng (idle end_prompt) → lần sau nối lại
                    break
                if msg.type != WSMsgType.TEXT:
                    continue  # frame âm thanh nhịp — web không phát
                try:
                    d = json.loads(msg.data)
                except ValueError:
                    continue
                t = d.get("type")
                if t == "tts":
                    state, tx = d.get("state"), d.get("text")
                    if state == "stop":
                        reply = " ".join(parts)
                        break
                    if tx:
                        parts.append(tx)
                        result = on_delta(tx)
                        if asyncio.iscoroutine(result):
                            await result
                elif t == "llm" and d.get("emotion"):
                    emotion = d["emotion"]
                # stt = echo tin mình vừa gửi → bỏ qua
            if reply is None:
                reply = " ".join(parts) if parts else FALLBACK_REPLY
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

    async def emit(obj):
        # aiohttp 3.14: StreamResponse.write là coroutine
        await resp.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())

    state = {"started": False, "text": ""}

    async def on_delta(sentence):
        prefix = " " if state["text"] else ""
        state["started"] = True
        state["text"] += prefix + sentence
        await emit({"type": "delta", "text": prefix + sentence})

    try:
        reply, emotion = await worker.run_turn(text, on_delta=on_delta)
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


async def settings_noop(request: web.Request) -> web.Response:
    # Đổi model Curb → không áp được cho não xiaozhi (T5.1 sẽ chốt số phận dropdown)
    body = await request.json()
    return _cors(
        web.json_response(
            {"conversation_id": request.match_info["conv"], "model_id": body.get("model_id")}
        )
    )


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
    app.router.add_patch("/api/conversations/{conv}/settings", settings_noop)
    app.router.add_route("OPTIONS", "/{tail:.*}", options_preflight)
    app.router.add_route("*", "/{tail:.*}", proxy)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


if __name__ == "__main__":
    log.info("bridge lên cổng %s → ws=%s backend=%s", PORT, WS_URL, OLD_BACKEND)
    web.run_app(build_app(), host="0.0.0.0", port=PORT, print=None)
