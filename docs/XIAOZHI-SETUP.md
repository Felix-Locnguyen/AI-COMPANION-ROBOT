# XIAOZHI-SETUP — Cài đặt & vận hành xiaozhi server (GĐ1)

> Trạng thái: **GĐ1 PASS 5/5 (2026-12-20)** — gate tiếng Việt: 5/5 ASR chính xác, 5/5 trả lời tiếng Việt rõ nghĩa, TTS phát thành công cả 5.
> Plan: `agent/ROADMAP-XIAOZHI.md` · Branch: `feat/xiaozhi-flow`

## 1. Tổng quan

```
py-xiaozhi (client ảo: mic/loa/GUI)          PC của bạn
   │  OTA  http://127.0.0.1:8003/xiaozhi/ota/
   │  WS   ws://172.19.0.2:8000/xiaozhi/v1/   (IP Docker bridge — xem §7)
   ▼
xiaozhi-esp32-server (Docker)                 deploy/xiaozhi-server/
   ├─ ASR  → Groq  whisper-large-v3-turbo     (whisper local KHÔNG hỗ trợ VN)
   ├─ LLM  → Gemini gemini-3.8-flash          (key từ backend/.env)
   └─ TTS  → EdgeTTS vi-VN-HoaiMyNeural       (miễn phí, 24kHz)
```

Deploy kiểu **minimal** (file `.config.yaml`, không MySQL/Redis/manager-web) — đủ cho GĐ1–GĐ4. Full module chỉ cần khi muốn web UI quản lý.

## 2. Cấu trúc file

```
deploy/xiaozhi-server/
├── docker-compose.yml        # image + port + volume patch (§5)
├── data/
│   └── .config.yaml          # TOÀN BỘ cấu hình + API key → gitignore, KHÔNG commit
├── patches/
│   └── gemini.py             # patch 1+2 (§5) — mount đè vào image
└── models/SenseVoiceSmall/model.pt   # 936MB (gitignore) — còn dùng nếu quay lại ASR local
```

`repo_clone/xiaozhi-esp32-server/` = source tham khảo (gitignore), `repo_clone/py-xiaozhi/` = client.

## 3. Deploy

```bash
cd deploy/xiaozhi-server
docker compose up -d          # image ghcr.nju.edu.cn/xinnan-tech/xiaozhi-esp32-server:server_latest
docker logs -f xiaozhi-esp32-server
```

Kiểm tra sống:

- `curl http://127.0.0.1:8003/xiaozhi/ota/` → 200 (OTA/HTTP)
- `ss -ltn | grep -E ':8000|:8003'` → LISTEN (8000 = WebSocket, 8003 = OTA + vision)
- Log khởi động phải có: `初始化组件: llm成功 GeminiLLM`, `asr成功 GroqASR`, `intent成功 nointent`

> Log server theo **UTC** (không phải giờ VN) — trừ 7 giờ để so với giờ máy.

## 4. Cấu hình (`data/.config.yaml`)

| Khối | Giá trị | Ghi chú |
|---|---|---|
| `LLM.GeminiLLM` | `model_name: gemini-3.8-flash`, `api_key` | key inject từ `backend/.env` (`GEMINI_API_KEY`) |
| `ASR.GroqASR` | `whisper-large-v3-turbo`, `api_key` | key từ `backend/.env` (`GROQ_API_KEY`) |
| `TTS.EdgeTTS` | `voice: vi-VN-HoaiMyNeural` | không cần key |
| `selected_module.Intent` | **`function_call`** (GĐ3) | trước là `nointent` — giờ bật cho tool `mika_control`; few-shot đã patch VN (§5.3, §5.5) |
| `TTS.EdgeTTS.language` | **`Tiếng Việt`** | `{{language}}` trong template mặc định `中文` → model reply Trung (§5.6) |
| `tool_call_timeout` | **`45`** | phải > `MIKA_WAIT_S=35` của mcp_server, nếu không tool bị cắt giữa chừng |
| `prompt` | dòng 1: quy tắc tiếng Việt + persona 小智 (Trung) | **GĐ8 (2026-12-25):** viết lại — trợ lý AI nghiêm túc/lịch sự/chính xác, không tên, không backstory (bỏ 小智/Đài Loan/meme) |

**Key:** chỉ nằm trong `.config.yaml` và `backend/.env` — cả hai đều gitignore. Không paste key vào chat/commit.

## 5. Patch bắt buộc (5 cái) — image stock KHÔNG chạy được với stack này

### 5.1 Gemini schema whitelist — `patches/gemini.py`

Tool schema của client (py-xiaozhi MCP) mang `default`/`minimum`/`maximum` → google SDK ném `Unknown field for Schema: default` trước khi gọi API. `_build_tools` giờ lọc schema theo whitelist (`type, format, description, items, properties, required, enum, nullable`), giữ nguyên tên property.

### 5.2 Gemini timeout — cũng trong `patches/gemini.py`

Stock gọi `generate_content(timeout=…)` nhưng `google-generativeai 0.8.6` chỉ nhận `request_options={"timeout": …}` → `TypeError` (lỗi này bị che giấu bởi lỗi §5.1 cho tới khi vá xong).

Mount trong `docker-compose.yml`:

```yaml
volumes:
  - ./patches/gemini.py:/opt/xiaozhi-esp32-server/core/providers/llm/gemini/gemini.py
```

### 5.3 `Intent` — few-shot tiếng Trung (đã xử lý ở GĐ3)

Chế độ `function_call` chèn few-shot **tiếng Trung** (`给我讲个故事吧`, `好呀，你想听什么…`, `拜拜`) ngay trước tin nhắn thật → model bắt chước và trả lời tiếng Trung dù prompt yêu cầu tiếng Việt → edge-tts giọng VN không phát được chữ Trung → câm.

- **GĐ1–GĐ2:** tắt bằng `Intent: nointent`.
- **GĐ3 (2026-12-22):** bật lại `function_call` cho tool `mika_control` + patch few-shot sang tiếng Việt trong `patches/connection.py` (§5.5). Regression: greeting/2+3/cuộc chuyện đều trả lời VN.

### 5.4 edge-tts 7.4.2 — `docker-compose.yml`

```yaml
command: sh -c "pip install -q edge-tts==7.4.2 && exec python app.py"
```

7.3.1 bug WS bị cắt sớm (`NoAudioReceived`) — đã fix ở 7.4.2 (upstream PR #529). Burst test VN: 5/5.

### 5.5 few-shot VN — `patches/connection.py` (GĐ3)

Copy `core/connection.py` từ image (`docker cp`) → dịch 5 chuỗi few-shot trong `_inject_tool_call_fewshot` sang tiếng Việt (user "Kể cho tôi một câu chuyện" / "Tạm biệt"…) → mount đè. Chỉ đổi string, không đổi logic. Làm cùng lúc với việc bật `Intent: function_call`.

### 5.6 `{{language}}` + must-call list — `patches/agent-base-prompt.txt` (GĐ3)

Hai lỗi khiến tool/prompt không hoạt động即使 Intent đã bật:

1. **`{{language}}` mặc định `中文`** — `prompt_manager` đọc `TTS.<voice>.language`, không set thì mặc định tiếng Trung → `output_language_directive` ra lệnh "MUST write EVERY response in 中文" → model reply Trung (dù persona có dòng VN). Fix: `TTS.EdgeTTS.language: "Tiếng Việt"` (config, không cần patch).
2. **Must-call list thiếu `mika_control`** — `<tool_and_knowledge>` trong template liệt kê play_music/hass/news/exit; model coi request điện thoại là "no tool fits" → reply "chưa hỗ trợ" dù tool có trong schema. Fix: patch template thêm `phone action → mika_control` (mount `patches/agent-base-prompt.txt:/opt/xiaozhi-esp32-server/agent-base-prompt.txt`).

## 6. py-xiaozhi (client ảo)

```bash
cd repo_clone/py-xiaozhi
uv sync --extra gui --extra tui      # 1 lần — uv quản lý Python 3.10
uv run python main.py                # GUI
```

- **`ctrl+j`** = bắt đầu nói (manual) · `ctrl+k` = auto · `ctrl+q` =abort · `ctrl+w` = ẩn GUI
- **WS chỉ mở khi nghe lần đầu** (`ctrl+j`) — không phải lúc khởi động. Log健康: `已连接到WebSocket服务器` ~3 s sau khi bấm.
- OTA trỏ local để khỏi cần activate: `http://127.0.0.1:8003/xiaozhi/ota/` (config: `~/.local/share/py-xiaozhi/config/config.json`)
- Server thấy client ở log `OTA请求设备ID: …`
- Nhớ: **không đóng cửa sổ/terminal** trong lúc test — lần thử gate trước đã bị kill (SIGINT) giữa chừng nên mất dữ liệu.

## 7. IP Docker bridge

WS trong config client dùng IP container (`ws://172.19.0.2:8000/…`). Sau `docker compose up -d` (tạo lại container) IP **có thể đổi** → nếu client không kết nối được:

```bash
docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' xiaozhi-esp32-server
# cập nhật URL trong ~/.local/share/py-xiaozhi/config/config.json
```

## 8. Nânh cấp image

```bash
cd deploy/xiaozhi-server && docker compose pull && docker compose up -d
```

Sau upgrade: kiểm tra lại 5 patch còn cần không (§5.1–5.6) — đặc biệt file `gemini.py`/`connection.py` trong image mới có thể đổi; nếu đổi thì phải vá lại (docker cp file mới ra rồi vá lại như trước).

## 9. Known issues (không chặn GĐ1)

| Vấn đề | Ảnh hưởng | Xử lý |
|---|---|---|
| `429 You exceeded your current quota` (Gemini free tier) | reply chết → fallback tiếng Trung → TTS câm | chờ reset quota / nâng plan / cân nhắc proxy |
| Latency 18–52s/câu | trả lời chậm (mạng VN không qua proxy) | cấu hình `http_proxy` trong LLM block khi có proxy |
| `end_prompt` (lời chia tay) vẫn tiếng Trung | câu cuối bị TTS fail | dịch `end_prompt` sang VN hoặc `enable: false` |
| Log `识别文本` không hiện sau khi đổi `nointent` | khó debug ASR — xem `大模型收到用户消息` thay thế | điều tra khi rảnh |
| `工具名称冲突: get_weather` (trước kia) | vô hại | bỏ qua |

## 10. Gate GĐ1 — kết quả chi tiết

5 câu (2026-12-20, server log UTC 13:37–13:46):

| Câu | ASR | Trả lời |
|---|---|---|
| Xin chào, bạn là ai? | ✅ | `Ủa alo?… Chào nha` (VN) |
| Hôm nay là thứ mấy? | ✅ | `Hôm nay là Chủ nhật nè má ơi` — đúng (CN) |
| Kể cho tôi một câu chuyện ngắn. | ✅ | chuyện Đài Bắc mưa/mèo đầy đủ, VN |
| Bao nhiêu cộng ba bằng năm? | ✅ | `Là số hai chứ mấy trời ơi` — đúng (5) |
| Tạm biệt, hẹn gặp lại. | ✅ | trả lời VN rõ nghĩa |

**5/5 ≥ AC 3/5 → PASS.** Không đổi provider ASR (không cần đi nhánh fail).

## 11. Bridge Web UI (GĐ2)

Chi tiết API: `docs/XIAOZHI-API-NOTES.md`.

```bash
# sau khi docker compose up -d + (tuỳ chọn) Curb cho dropdown
OLD_BACKEND_URL=http://127.0.0.1:8000 \
BRIDGE_PORT=8010 \
python deploy/xiaozhi-server/bridge/bridge.py
```

- Frontend `npm run dev` → `VITE_API_BASE=http://localhost:8010` (`.env.development`).
- Chat: `POST :8010/api/chat/stream` (NDJSON) → WS xiaozhi.
- `OLD_BACKEND_URL` phải trỏ đúng uvicorn Curb nếu还想 dropdown Đổi Não; nếu không chạy Curb thì proxy sẽ lỗi ở các endpoint models/providers (chat vẫn chạy).

## 12. MCP server `mika_control` (GĐ3)

```bash
# TRƯỚC khi chat — xiaozhi init MCP lúc WS hello; mcp_server down = tool không thấy
cd mcp_server
set -a && . ../backend/.env && set +a   # MIKA_BASE_URL, MIKA_TOKEN
uv run python tools.py                   # streamable-http :8020/mcp
```

- xiaozhi nối qua `data/.mcp_server_settings.json` → `http://host.docker.internal:8020/mcp` (service server cần `extra_hosts: host.docker.internal:host-gateway` — đã có trong compose).
- Unit test: `cd mcp_server && uv run pytest -q`.
- Log kiểm tra: `docker logs xiaozhi-esp32-server | grep '可用工具'` → `['mika_control']`.
- Chi tiết: `docs/XIAOZHI-API-NOTES.md` §7.
