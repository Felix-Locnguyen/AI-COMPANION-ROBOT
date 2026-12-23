# XIAOZHI-API-NOTES — Web UI → xiaozhi (GĐ2)

> Nguồn: `deploy/xiaozhi-server/bridge/bridge.py` + WS protocol (`repo_clone/xiaozhi-esp32/docs/websocket.md`).
> Plan: `agent/ROADMAP-XIAOZHI.md` §GĐ2 · Setup: `docs/XIAOZHI-SETUP.md`

## 1. Sơ đồ port

| Port | Ai | Vai trò |
|------|-----|---------|
| **8010** | **bridge** | Frontend `VITE_API_BASE` — NDJSON chat + proxy dropdown |
| 8000 | xiaozhi server | WebSocket chat (`/xiaozhi/v1/`) |
| 8003 | xiaozhi server | OTA + vision |
| 8000 (uvicorn) | **Curb** (tuỳ chọn) | Chỉ còn nếu chạy song song — models/providers/keys |

> ⚠️ Curb mặc định **:8000** trùng WS xiaozhi. Khi chạy song song: Curb giữ 8000 **hoặc** đổi; bridge mặc định proxy `OLD_BACKEND_URL=:8001` — **set env khớp Curb thật**.

## 2. Bridge endpoints

| Method | Path | Behavior |
|--------|------|----------|
| POST | `/api/chat/stream` **and** `/chat/stream` | NDJSON → xiaozhi WS (alias `/api/…` để proxy không nuốt) |
| PATCH | `/api/conversations/{id}/settings` | **No-op** trả 200 ( não xiaozhi cố định ở `.config.yaml`) |
| OPTIONS | `*` | CORS preflight |
| * | khác | Proxy → `OLD_BACKEND_URL` (Curb: `/api/models`, `/api/providers`, keys…) |

### NDJSON contract (frontend không đổi)

Request:

```http
POST /api/chat/stream
Content-Type: application/json

{"message":"xin chào","conversation_id":"t1"}
```

Response (`application/x-ndjson`):

```
{"type":"delta","text":"…"}
{"type":"delta","text":"…"}
{"type":"done","data":{"conversation_id":"t1","message_id":"…","reply":"…","postExpression":"happy","source":"ai","sources":[],"openUrl":null}}
```

- rỗng `message` → `400 {"detail":"Message trống"}`
- xiaozhi chết / handshake fail → vẫn `done` với fallback VN (nếu chưa emit delta nào thì delta fallback trước)

## 3. WS → server (những gì bridge dùng)

```
ws_connect(XIAOZHI_WS_URL + ?device-id=web-<conv_id>)
→ {"type":"hello","version":1,"features":{},"transport":"websocket","audio_params":{…}}
← {"type":"hello", …}   (session_id optional)

→ {"type":"listen","state":"detect","mode":"manual","text":"<user>"}
← {"type":"stt","text":"…"}                    // echo — bridge bỏ
← {"type":"tts","state":"sentence_start","text":"…"}  → delta
← {"type":"tts","state":"stop"}                → done
← binary Opus                                 → bỏ (web không phát)
← {"type":"llm","emotion":"…"}                → postExpression
```

- **Không** gửi `features.mcp` từ web → không có client MCP trên bridge (GĐ3 sẽ xử lý MCP server-side).
- Auth: minimal install **không** bắt JWT; `device-id` query là đủ (server tạo session theo kết nối).
- Một `conversation_id` = một `Worker` WS (ngữ cảnh trong `ConnectionHandler`).
- `TURN_TIMEOUT=90`s — hết giờ → fallback nếu chưa có `tts.stop`.

## 4. Gotchas (từ GĐ1 + code)

| # | Gotcha | Ảnh hưởng |
|---|--------|-----------|
| 1 | ~~`Intent = nointent`~~ → **GĐ3: `function_call`** | Đã bật (2026-12-22) cho tool `mika_control`; few-shot Trung patch qua `patches/connection.py` + `{{language}}`/must-call fix (SETUP §5.3–5.6). Regression VN pass. |
| 2 | Gemini free 429 | Reply chết → fallback; xem log server |
| 3 | Latency 18–52s | Chưa có proxy — TURN_TIMEOUT 90s đủ nhưng chậm |
| 4 | Docker bridge IP đổi mỗi `compose up` | py-xiaozhi WS URL (XIAOZHI-SETUP §7); bridge dùng `127.0.0.1:8000` — ổn định hơn |
| 5 | Bridge **không** GC worker | shortcut multi-user; 1 người vài session OK |
| 6 | Smoke Playwright vẫn trỏ Curb :8002 | **Chưa rewrite** — tách khỏi GĐ2; test UI manual trước |

## 5. Start order (GĐ2 + GĐ3)

```bash
# 0) MCP server (GĐ3) — TRƯỚC khi chat, xiaozhi init lúc WS hello
cd mcp_server && set -a && . ../backend/.env && set +a && uv run python tools.py

# 1) não
cd deploy/xiaozhi-server && docker compose up -d

# 2) Curb (chỉ dropdown) — port thật của bạn
cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 3) bridge
OLD_BACKEND_URL=http://127.0.0.1:8000 \
BRIDGE_PORT=8010 \
XIAOZHI_WS_URL=ws://127.0.0.1:8000/xiaozhi/v1/ \
python deploy/xiaozhi-server/bridge/bridge.py

# 4) frontend
cd frontend && npm run dev   # VITE_API_BASE=http://localhost:8010 (.env.development)
```

Kiểm tra nhanh:

```bash
curl -sN -X POST localhost:8010/api/chat/stream \
  -H 'Content-Type: application/json' \
  -d '{"message":"xin chào","conversation_id":"t1"}'
```

---

## 6. T2.4 — Trang / tính năng sống vs chết

Inventory frontend gọi API (qua bridge):

| Feature | Trạng thái | Đường đi | Ghi chú T5.1 |
|---------|------------|----------|----------------|
| Chat stream (gõ/Enter) | **Sống** → xiaozhi | `POST /api/chat/stream` | Giữ |
| Robot 3D / OLED expression | **Sống** | local + `postExpression` | Giữ |
| Đổi Não (dropdown) | **Sống** → gateway `/v1` | `GET /api/models`, `PATCH /settings` → `users.active_model_id` | **Giữ vĩnh viễn** (GĐ4.5) |
| PATCH conversation settings | **Sống** → proxy Curb | bridge → `PATCH :8001` (Curb ghi global) | Model-per-conversation chết — chỉ global (GĐ4.5) |
| Mic / STT / TTS / Voice mode | **Chết** (T2.3) | đã gỡ HTML+JS | — |
| Chip AI THẬT / MÔ PHỎNG / trust | **Chết** (T2.3) | đã gỡ chatUI | — |
| Attachment preview | **UI-only** | không gửi file (locked) | Giữ preview hoặc bỏ T5.1 |
| Think (nút) | **Dead-end** toast | không API | Bỏ T5.1 |
| Conversations history (sidebar) | **Không có UI** trong `frontend/js/chat` | Curb `GET /api/conversations` chưa được gọi | Không cần port |
| Training / feedback | **Không có UI** | Curb API chưa được gọi | Không cần port |
| Voice config / `/api/stt` `/api/tts` | **Chết** | export đã xóa khỏi robotApi | — |

**ĐÃ CHỐT (T5.1, 2026-12-23):** giữ **chat + Đổi Não vĩnh viễn**; lịch sử / training / voice / mic **không port**. Web chỉ cần chat + Đổi Não — mọi thứ còn lại của Curb là mồ côi hoặc đã gỡ, không migrate UI.

### Smoke test (chưa sửa — ngoài GĐ2)

`frontend/tests/smoke.spec.js` còn assert `#btn-mic`, `#voice-live-modal`, `[data-source-chip]` → sẽ fail. Chạy lại smoke chỉ sau khi cập nhật spec (task riêng).

---

## 7. GĐ3 — MCP `mika_control` wiring

```
xiaozhi container ──streamable-http──▶ host:8020/mcp ──REST──▶ Mika phone :8765
  data/.mcp_server_settings.json         mcp_server/ (uv, mcp SDK 2.x MCPServer)
  Intent: function_call                    └─ tool mika_control(goal)
  tool_call_timeout: 45                       └─ MikaClient (port từ backend) — wait 35s
  patches: connection.py · agent-base-prompt.txt
```

### File liên quan

| File | Vai trò |
|------|---------|
| `mcp_server/{pyproject,tools,mika_client}.py` + `tests/` | SDK `mcp` 2.x (`MCPServer` — FastMCP đã rename); entry `uv run python tools.py`; 6 unit test mock httpx/respx |
| `deploy/xiaozhi-server/data/.mcp_server_settings.json` | `mcpServers.mika` → `host.docker.internal:8020/mcp` |
| `deploy/xiaozhi-server/data/.config.yaml` | `Intent: function_call` · `tool_call_timeout: 45` · `EdgeTTS.language: Tiếng Việt` |
| `deploy/xiaozhi-server/patches/connection.py` | few-shot function_call dịch VN (root cause hồi đáp Trung #1) |
| `deploy/xiaozhi-server/patches/agent-base-prompt.txt` | must-call list + `mika_control` (model từng từ chối gọi tool) |
| `deploy/xiaozhi-server/docker-compose.yml` | mount 2 patch trên + `extra_hosts` cho server service |

### Contract tool

- Input: `{goal: string}` (rỗng → JSON lỗi, không gọi Mika).
- Output (giữ shape Curb để model tự giải thích):
  - success: `{"ok":true,"status":"done","result":{…}}`
  - chưa terminal: `{"ok":false,"status":…,"reason":…,"task_id":…}`
  - lỗi: `{"ok":false,"status":"error","note":"…"}` (offline / 401 / timeout — không nổ chat, stream vẫn `done`)

### Trạng thái (2026-12-22)

| Task | Status |
|------|--------|
| T3.1 scaffold + list tools | ✅ `tools/list` qua curl thấy `mika_control` |
| T3.2 port + unit test | ✅ `uv run pytest -q` → 6 passed (happy/empty/401/offline/timeout/env) |
| T3.3 xiaozhi thấy tool | ✅ log `可用工具: ['mika_control']`; regression VN pass (chào/2+3/cuộc chuyện) |
| T3.4 E2E phone thật | ⏳ **chờ Mika online** — :8765 connection refused (app chưa bật Connect through Wi-Fi) |
| T3.5 lỗi | ◐ offline đã test qua chat (reply rõ "chưa kết nối được Mika", không treo); 401/timeout unit-level; chat-level 401/timeout chờ phone |

### Deviations so với plan

- `mcp` SDK cài về **2.x** → `FastMCP` đổi tên `MCPServer` (`mcp.server.mcpserver`), host/port/path truyền qua `mcp.run(transport="streamable-http", …)` thay vì constructor.
- Bỏ `server.py` (wrapper tròn gây circular import với `tools.py`) — entry duy nhất `uv run python tools.py`.
- Ngoài plan: phát hiện `{{language}}` mặc định `中文` + must-call list thiếu tool → cả hai phải patch mới E2E được (§5.6 SETUP).

---

## 8. GĐ4.5 — Gateway Đổi Não (`POST /v1/chat/completions`)

```
xiaozhi (CurbLLM) ──Bearer XIAOZHI_GATEWAY_TOKEN──▶ Curb :8001 /v1/chat/completions
  config .config.yaml                                │ resolve users.active_model_id
  (model_name=curb bị bỏ qua)                       ├─ groq   → api.groq.com/openai/v1
web dropdown → bridge PATCH settings ──────────────▶ │  gemini → generativelanguage…/v1beta/openai
  (proxy, không còn no-op)                          ├─ ollama → localhost:11434/v1
                                                    └─ … OPENAI_COMPATIBLE map
```

- **Nguồn não duy nhất:** `users.active_model_id` (migration `e3f4a5b6c7d8`). `PATCH /api/conversations/{id}/settings` ghi cột này — conv id trong URL chỉ tương thích. **Không restart** khi đổi dropdown.
- **Auth:** `hmac.compare_digest` Bearer; token rỗng → fail-closed 403. Sai → 403 OpenAI shape.
- **Passthrough:** `messages/tools/stream` nguyên văn (httpx stream; stream relay đã giải nén — Google gzip mà `aiter_raw` sẽ khiến client lỗi `utf-8 0x8b`). Lỗi upstream → bọc `{"error":{…}}` + status gốc.
- **Chạy:** `cd backend && ../.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8001` — **phải 0.0.0.0** (container qua `host.docker.internal` → 172.17.0.1, không phải 127.0.0.1).
- **Token:** `backend/.env:XIAOZHI_GATEWAY_TOKEN` == `.config.yaml:LLM.CurbLLM.api_key` (gitignore cả hai).

### E2E kết quả (2026-12-24, PASS)

| Case | Kết quả |
|------|---------|
| 403 sai token / thiếu header / token chưa set | ✅ OpenAI shape |
| PATCH settings qua bridge → 200 | ✅ ghi `active_model_id` |
| Đổi dropdown ollama ↔ groq ↔ gemini → chat model mới **ngay, không restart** | ✅ gateway log thấy label model đổi |
| Non-stream + SSE stream | ✅ (ollama 200/3s, groq stream, gemini stream) |
| Lỗi upstream live: 400 (thinking param), 429 (groq ITPM), 503 (Gemini demand) | ✅ bọc shape OpenAI, chat fallback rõ ràng |
| `memory_save` qua gateway | ✅ PG `memories` 1→2 (`kind=preference`) |
| `memory_list` → trả lời đúng | ✅ *"Bạn thích trả lời ngắn gọn không dài dòng"* (groq gpt-oss, 2 stream 334/365ms) |

### Gotchas đã gặp (đã fix / đã ghi nhận)

1. **`thinking: low` trong CurbLLM** → groq qwen 400 `property 'thinking' is unsupported` → **bỏ key `thinking`** khỏi block (thiếu config = không inject).
2. **Google gzip + `aiter_raw()`** → xiaozhi lỗi `'utf-8' codec can't decode byte 0x8b` → **`aiter_bytes()`** trong stream relay.
3. **Curb restart** làm socket keep-alive trong openai-client của xiaozhi chết → lượt đầu treo tới timeout → **restart xiaozhi sau khi restart Curb** (poolconnexion mới).
4. **groq `qwen/qwen3.8-27b` ITPM 7000** < 2 lượt × ~4k prompt function_call → 429 giữa chừng. **`openai/gpt-oss-120b`** (id=6, cùng key) chạy FC ổn — đã re-activate trong DB.
5. **Gemini OpenAI-compat + tools:** lượt 2 replay assistant `functionCall` thiếu `thought_signature` → 400 (chưa patch — nếu muốn dùng Gemini làm não chính phải xử lý side xiaozhi). Gemini free còn hay 503 transient.
6. **mimo-v2.5-pro** trong DB → upstream 400 `Unsupported model` (tên model cũ) — không dùng được như vậy.
7.groq key Curb DB **cùng key** xiaozhi GroqLLM (mask `••••AtFB`) — giới hạn dùng chung tổ chức.
