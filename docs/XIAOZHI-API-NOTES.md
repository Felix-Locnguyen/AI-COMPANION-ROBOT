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

---

## 9. GĐ6 — Web search SearXNG · TTS relay · Hàng chờ chat (A+B+C)

> Nguồn chi tiết: `agent/TASK-WEB-SEARCH-AND-TTS.md`. Ba plan gộp 1 lần deploy.

### A — `web_search` → SearXNG local (không cần API key)

- **Patch:** `deploy/xiaozhi-server/patches/web_search.py` (base = bản trong image, md5 khớp `repo_clone/.../plugins_func/functions/web_search.py`) + mount 1 dòng trong `docker-compose.yml` (sau 4 patch cũ).
- **3 sửa trong patch:** (1) `base_url` reader với default `http://host.docker.internal:8888` (**KHÔNG localhost** — 2 container khác docker network, phải qua `extra_hosts`); (2) gate api_key bypass: `if not api_key and provider != "searxng":`; (3) `_searxng()` format `【联网搜索结果】` y hệt `_search_metaso` + `elif provider == "searxng"`.
- **Config:** `.config.yaml:plugins.web_search.provider: "searxng"` + `base_url` — **file gitignored** (`deploy/xiaozhi-server/data/`) → fresh-machine deploy phải set lại tay.
- SearXNG: container `searxng` `:8888` (bare `docker run`, không compose trong repo), `deploy/searxng/settings.yml` bật `formats: [html, json]`.
- Lỗi SearXNG/timeout → nhánh except sẵn có trong plugin → LLM nhận chuỗi lỗi, không crash.

### B — Web chat phát giọng xiaozhi (relay, không re-synth)

- **Flow:** bridge gom BINARY opus frames (1 WS msg = 1 packet 60ms, `sendAudioHandle.py:284`) tới khi nhận TEXT `tts:stop` (server đã `_wait_for_audio_completion` :314 → audio về đủ trước stop :326) → decode `opuslib_next.Decoder(24000, 1)` từng packet (`frame_size=1440`, mirror `core/utils/util.py:516-532`) → PCM s16le → `ffmpeg` pipe → mp3 (probe `libmp3lame` lúc import, thiếu → WAV fallback) → base64 → NDJSON **`{"type":"audio","mime","data"}` ngay trước `done`**.
- **Contract:** `delta* → [audio] → done` — **additive**, type cũ không đổi. Lỗi decode/encode → log + bỏ audio, text không bao giờ hỏng.
- **Frontend:** `robotApi.handleLine` thêm nhánh `audio` → `onAudio`; `chatController.runChatTurn` phát `new Audio(dataUrl)`, miệng khớp **thời lượng thật** (`onended` → `setRobotExpression(postExpr)`; không audio/muted → ước lượng 2.2–5.5s cũ); nút 🔁 trên bubble (`chatUI.finalize`, closure giữ `audioDataUrl`); nút 🔊/🔇 `#btn-mute` (localStorage `cube_audio_muted`, mặc định bật).
- **Gotcha:** autoplay policy → Send/Enter gesture unlock; `play()` reject → toast + miệng về idle. **EdgeTTS flaky** (`closed the connection…`, server đã pin 7.4.2) → lượt đó mất audio, text vẫn OK. Bridge HELLO advertise 16k nhưng server gửi **24k** (config `audio_params`) — decode @24000.
- **Deploy:** `bridge.py` bind-mount `./bridge:/opt/bridge` nhưng process chỉ đọc lúc start → sau khi edit **bắt buộc** `docker compose restart xiaozhi-bridge` (`up -d` không tự restart bridge vì service block không đổi).

### C — Hàng chờ tin nhắn (gõ được khi AI đang suy nghĩ)

- **Nguyên nhân cũ:** `handleChatSubmit` disable `#chat-input` + `#btn-action` trong toàn bộ lượt → **đã gỡ**.
- **State machine:** cờ `busy` + `queue[]` FIFO **cap 5** — 1 funnel duy nhất (Enter/Send/quick-prompt đều qua `handleChatSubmit`): enqueue hiện bubble user ngay → `processQueue()` (`busy` → hết queue mới tắt). Lỗi 1 lượt → vẫn chuyển lượt sau. Đủ 5 pending → toast, **không** reset input (chữ không mất).
- **Chip:** `#queue-chip` (first child của `#chat-form`) — `⏳ N tin đang chờ gửi`, ẩn khi rỗng.
- **C3:** đầu `runChatTurn` gọi `stopSpeaking()` — lượt mới (kể cả từ queue) dừng audio lượt trước, 2 giọng không chồng.
- **Clear-history:** queue + busy **giữ nguyên** (E2E: xóa log giữa chừng → lượt kế tiếp sang session mới). Quirk sẵn có (chấp nhận): turn đang chạy set lại `conversationId` cũ lúc `done` → vài lượt sau có thể rơi vào phiên cũ tới khi hết queue.
- **Reload trang → queue mất** (MVP chấp nhận). Tốc độ trả lời không đổi — queue chỉ gom chờ, latency thật ở LLM + EdgeTTS (task riêng).

---

## 10. GĐ7 — Mood 2 chế độ · TTS fail-fast · latency log

> ⚠️ **SUPERSEDE 2026-12-25 (GĐ8):** user yêu cầu **serious-only** → mood 2 chế độ **ĐÃ GỠ** (`set_mood` tool + `test_mood.py` + `<mood_system>` + `[MOOD:]` marker + `mood.txt` + example3 few-shot), system prompt viết lại thành **trợ lý AI nghiêm túc** (bỏ persona 小智/Đài Loan/meme, `end_prompt` lịch sự, emoji always-off, exit farewell tiếng Việt). `.config.yaml` `prompt:` (gitignored) phải set lại tay trên máy mới. Các mục dưới đây còn giá trị lịch sử (TTS fail-fast, latency log, T3 model vẫn chạy).

> Nguồn: `agent/PLAN-CHAT-IMPROVEMENT.md` (T1–T4). Deploy đã chạy: UPDATE model 5→6 → `restart bridge` → kill MCP pid → `./start.sh` (compose `up -d` recreate xiaozhi với mount thứ 8).

### T1 — Mood (file 2 phía + marker cuối prompt)

- **Cơ chế 2 phía:** mcp `set_mood` ghi `deploy/xiaozhi-server/data/mood.txt` (`MOOD_FILE` env-overridable, anchor `__file__`) — `data/` mount trọn vào container nên 2 phía thấy CÙNG file; xiaozhi đọc lúc init trong `_init_prompt_enhancement` (patches/connection.py) → append marker **SAU** `build_enhanced_prompt` (cache TTL 300s keyed `prompt_hash` — append trong bản cache thì mood cũ đóng băng 5 phút).
- **Marker** (vị trí cuối system prompt = attention cao nhất): `[MOOD: {mood}] (ACTIVE mood now — not a past event). If the user asks to change mood… you MUST call set_mood first…`. Log INFO 1 dòng/connection: `GĐ7 mood marker appended: mood=… prompt_len=…`.
- **Prompt 2 mốc trong `agent-base-prompt.txt` (mount):** block `<mood_system>` (quy tắc 2 mood, must-call điều2) + clause appended vào dòng Must-call tools (L65). Không có mood dropdown frontend — đổi bằng lời/thông điệp.
- **Few-shot `set_mood` (示例3) HIỆN TẮT** (`if False and "set_mood" in tool_names` — connection.py ~L888): E2E chứng minh few-shot hoàn thành (`{"status":"saved"}`) làm model TIN mood đã đổi → reply ack "Đã ở chế độ X rồi" mà KHÔNG call tool (kể cả khi marker nói khác; self-report "vui_ve" dù marker serious). Tắt → state belief đúng → cả 2 hướng call sạch. Muốn bật lại: thử example hướng `serious` (khớp default mới — user đổi default sang serious 2026-12-24) hoặc cấu trúc không kèm kết quả "saved".
- **Fix cốt lõi — injection timing:** `_inject_tool_call_fewshot()` chuyển từ connection-init (chạy TRƯỚC async `_initialize` → `get_functions()` rỗng → skip im lặng — lỗi ngầm làm example exit/direct_answer nhiều khả năng chưa bao giờ vào context) sang `chat()` **SAU** `_fut.result(timeout=10)` (chờ init tools của GĐ4) + guard `_fewshot_done` (inject 1 lần/connection). Render an toàn: `dialogue.py` tách `is_temporary` → few-shot luôn đứng TRƯỚC actual messages bất kể thứ tự put. Log INFO: `已注入工具调用 few-shot 示例: [tool_names]` (chứa `set_mood` khi MCP đã connect).
- **Verify E2E:** mcp `logs/mcp.log`: `tool set_mood status=saved {'mode': …}`; xiaozhi: `执行服务端MCP工具 set_mood，参数: {'mode': …}` (+ `执行工具: set_mood` bên unified_tool_manager). **Không tin self-report probe** ("mood hiện tại là gì?") — model trả lời sai được; verify bằng quote marker ("in dòng bắt đầu [MOOD:") hoặc HÀNH VI (dưới serious: trả lời cấu trúc, không meme/nói móc — đã test câu sâu 1060 ký tự + câu khuyên ngủ 703 ký tự sau restart).

### T2 — TTS fail-fast + forward text

- **Patch base = bản trong IMAGE** `core/providers/tts/base.py`: **761 dòng, md5 `cc8a65af72f394c512ebf01b0885db14`** — `docker cp` từ container + md5 gate. **`repo_clone` là 782 dòng, md5 khác — KHÔNG dùng làm base.** Mount thứ 8 trong `docker-compose.yml`.
- **Diff:** `max_repeat_time = 5 → 1` (2 chỗ) + 8 dòng log f-string đổi `{5 - …}` → `{1 - …}` + **1 dòng forward text trong nhánh `else:` failure** của `to_tts_stream`: `tts_audio_queue.put((SentenceType.FIRST, None, original_text, …))`. **BẮT BUỘC trong `else:`** — `return None` sau vòng lặp dùng chung success+failure; put trước return → success cũng send `sentence_start` lần 2.
- **E2E proof:** EdgeTTS lỗi (rate-limit) → `语音生成失败1次` → `ERROR` (đúng 1 attempt, không 5) → `发送第一段语音: <text>` → web nhận câu trả lời thật, không FALLBACK_REPLY, không storm >90s. edge-tts 7.4.2 giữ inner `max_retries=2` (bounded ~seconds, chấp nhận).

### T2b — latency log (bridge `run_turn`)

- Format: `turn conv=<id> asr→delta=<ms> tts→frame=<ms>` — 4 mốc timestamp: `stt` (ASR-end) · first `tx` (delta đầu) · `tts start` · first BINARY (frame đầu). Thiếu frame → `-`.
- Số đo thực: turn thường `asr→delta=1595ms tts→frame=1692ms`; turn reasoning gpt-oss ~12s asr→delta; EdgeTTS rate-limit → `tts→frame=-` (text vẫn về nhờ T2 forward).

### T3 — model nhanh (runtime + seed + env)

- `users.active_model_id` **5 (deepseek) → 6 (groq `openai/gpt-oss-120b`)** — runtime UPDATE (không cần restart). Seed thêm NULL-guard trước `db.commit()` (DB mới không còn 400 gateway). `.env` + `.env.example` đổi **CẶP** `DEFAULT_PROVIDER=groq` + `DEFAULT_MODEL=openai/gpt-oss-120b` (đổi 1 dòng không → seed lookup model name dưới sai provider). Seed idempotent: chạy lại giữ 6 ✓.

### E2E kết quả + gotchas

- **4 loại câu:** đổi mood ✓ (cả 2 hướng, nhiều lần) · sâu/nghiên cứu → `web_search` fire ✓ · phone → `mika_control` fire ✓ (phone REST :8765 vẫn tắt — tool trả JSON not-connected, đã ghi nhận từ GĐ3) · câu thường không tool ✓. Persistence ✓: set serious → `docker restart xiaozhi` → connection mới đọc marker serious → hành vi serious.
- **groq TPM 8000 vẫn là ràng buộc:** burst lượt test → 429 → xiaozhi trả `system_error_response` ("Mình bận chút xíu…", `.config.yaml` L233) — KHÔNG phải bug tool (tool exec TRƯỚC khi continuation 429). Giãn lượt ≥30–60s giữa các turn test.
- **Deploy recipe (đã chạy):** runtime UPDATE → `docker compose restart bridge` (service key = `bridge`) → `kill $(cat logs/mcp.pid)` (start.sh bỏ qua :8020 đang sống) → `./start.sh` (L12 `up -d` recreate xiaozhi theo mount mới; L29-32 start MCP nếu :8020 down) → confirm :8020 xanh TRƯỚC tin nhắn chat đầu (tool list fetch lúc WS hello).
- **Gates cuối:** backend **101** · mcp **21** · `npm run build` ✓ · smoke **6/6** · seed idempotent ✓. ROADMAP không tick (user review).

---

## 11. GĐ8 (2026-12-25) — Tăng tốc phản hồi + Mika tóm tắt đầu ra

- **P1a EdgeTTS fail-fast:** patch mới `patches/edge_tts.py` (base = `core/providers/tts/edge.py` 74 dòng, md5 `297b52fd3ff884a6bcecf53699a998da`), mount thứ 9; `connect_timeout=3`, `receive_timeout=8`, `max_retries=0` (trước: 10s×3 retry/lỗi → 2 câu lỗi ~22s+).
- **P1b text stream độc lập TTS:** `patches/connection.py` gửi WS event `llm_delta` (mỗi chunk text) + `llm_done` (depth 0, mọi nhánh kết thúc kể cả lỗi). `bridge/bridge.py` đọc `llm_delta` làm nguồn text chính (fallback `tts sentence_start`), gặp `llm_done` chỉ chờ thêm `AUDIO_TAIL_TIMEOUT` (mặc định 5s, env trong compose) cho audio rồi chốt lượt với `audio=cut`; lượt sau `_drain_stale()` bỏ message cũ (tối đa 30s) để không lẫn audio cũ (giữ WS, không mất ngữ cảnh). `shortcut: audio dài quá 5s sau khi LLM xong sẽ bị bỏ; tăng AUDIO_TAIL_TIMEOUT hoặc stream audio nếu cần`.
- **P0 trim tool/prompt (không đổi model):** giữ `deepseek-chat` (id 5). `.config.yaml` `Intent.function_call.functions` chỉ còn `web_search`; `patches/agent-base-prompt.txt` bỏ must-call/mô tả cho `play_music`/`hass`/`get_weather`/`get_news_from_newsnow`/`change_role`, giữ must-call `web_search`, `mika_control`, `memory_*`, `handle_exit_intent`.
- **P2 Mika:** `mika_client.conversation()` gọi `GET /api/v1/conversations/{id}`; `wait_until_done` deadline tính bằng `time.monotonic()` (bỏ bộ đếm ảo `waited += poll_s + 1`); `MIKA_WAIT_S` mặc định 120s. `mika_control` khi `done` trả `{ok, status:"done", task_id, reply, turns:[{user_text, outcome}]}` (tối đa 5 turn cuối, outcome ≤1200 ký tự; fallback `reply` từ turn cuối nếu thiếu `answer`, query conversations lỗi thì bỏ qua); description hướng dẫn LLM tóm tắt ngắn tiếng Việt, không đọc nguyên văn JSON/Markdown.
- **Live E2E web_search:** curl `/api/chat/stream` hỏi giá vàng → `asr→delta=1203ms`, `web_search` gọi 2 lần, reply 717 ký tự đầy đủ, tổng 10.4s (EdgeTTS vẫn fail do service-side close → `audio=cut`, text không bị chặn).
- **Live Mika:** phone `192.168.1.107:8765` timeout (cùng mạng chưa tới được) → tool trả lỗi kết nối sau 30s như thiết kế; happy path verify bằng unit test respx (20 mcp tests).
- **Test:** backend 101 passed, mcp 20 passed.

---

## 12. GĐ9 (2026-12-25) — TTS local stream từng câu (thay EdgeTTS cho web chat)

- **Nguyên nhân EdgeTTS kém:** test trực tiếp: câu 35 ký tự OK 0.6–0.9s; câu 118 ký tự 10–11s; câu 193 ký tự fail `ConnectionClosedBeforeAudio`; gọi ~10 lần liên tiếp bị rate-limit (cả câu ngắn cũng fail). Pipeline cũ còn gom audio tới hết lượt (1 blob) + cắt tail 5s → mất tiếng/cắt câu.
- **Kiến trúc mới:** `tts_server/` (uv, Python 3.11, `piper-tts` ONNX, model `vi_VN-vais1000-medium` ~61MB ở `tts_server/models/` — gitignored) chạy host `:8021` (`POST /tts {text}` → WAV 22.05k, `GET /health`), start.sh bật cùng MCP. Synth ~0.08–0.15s/câu, offline hoàn toàn.
- **xiaozhi:** `patches/tts_base.py` `to_tts_stream()` return sớm nếu `device_id` bắt đầu `web-` → web không gọi EdgeTTS (vẫn nhận `tts stop` để dọn turn); thiết bị khác giữ nguyên EdgeTTS.
- **bridge:** đọc `llm_delta` → `SentenceSplitter` (câu đầu tách sớm ở dấu phẩy, câu sau dấu kết câu; không tách `131,5`/`999.9`; cap 220 ký tự) → `_clean_for_speech` (bỏ markdown/URL) → `POST :8021/tts` (retry 1 lần) → ffmpeg MP3 48kbps 24k mono → emit NDJSON `{"type":"audio_chunk","mime":"audio/mpeg","data":...}` ngay từng câu. Bỏ `AUDIO_TAIL_TIMEOUT`/audio opus decode; `llm_done` → flush câu cuối → chờ hết chunk → `done`. Log: `turn conv=.. asr→delta=.. audio_first=.. chunks=N`.
- **frontend:** `robotApi.js` gọi `onAudio` cho cả `audio_chunk`; `chatController.js` hàng đợi chunk (`drainAudioQueue`) phát ngay chunk đầu, nối tiếp hết câu; `stopSpeaking()` tăng `audioTurn` để huỷ queue lượt cũ; nút 🔁 phát lại đủ chuỗi chunk; mute vẫn giữ; bong bóng + 🔁 done như cũ.
- **Số đo live:** câu 3 đoạn 367 ký tự: delta đầu 494ms, audio_chunk đầu 816ms (cách delta 321ms), 4 chunk khớp 4 câu, done 1579ms; câu có `web_search` (133 ký tự): delta 1719ms, audio đầu 2124ms (404ms sau delta), 2 chunk, done 2338ms. Log xiaozhi không còn EdgeTTS fail cho web.
- **Test:** `tts_server` unittest 2 OK; `bridge/test_bridge.py` 4 OK (chạy trong container); backend 101; mcp 20; `npm run build` OK; smoke 6/6.
- **Lưu ý:** giọng nam/nữ đổi bằng model Piper (`tts_server/models/` + `PIPER_MODEL`); giọng tự nhiên hơn → cân nhắc VieNeu-TTS; muốn phát trên thiết bị ESP vẫn dùng EdgeTTS như cũ.
