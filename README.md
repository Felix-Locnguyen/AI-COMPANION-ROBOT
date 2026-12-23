# AI Companion Robot

Ứng dụng mô phỏng robot AI gồm:
- Backend FastAPI, PostgreSQL, SQLAlchemy/Alembic và các provider AI.
- Frontend Vite + vanilla JavaScript + Three.js.
- **Não xiaozhi** (Docker) + **bridge** (`:8010`) + **MCP server** (`:8020`) — chat web đi qua bridge → xiaozhi (GĐ2/GĐ3/GĐ4).

> **ĐÃ CHỐT (T5.1):** chỉ giữ **chat + Đổi Não** (gateway `/v1`); lịch sử / training / voice / mic của Curb không port.

## Sơ đồ dữ liệu (GĐ4.5)

```
Web (frontend :5173)
  │  chat stream (NDJSON)
  ▼
bridge :8010 ──WS──▶ xiaozhi server :8000 (Docker, não LLM + TTS)
  │                      │  MCP :8020 (mika_control, memory_*)
  │                      ▼
  │                 CurbLLM ──POST /v1/chat/completions──▶ backend Curb :8001 (gateway)
  │                                                             │ resolve key + model
  ▼                                                             ▼ (users.active_model_id)
Đổi Não (dropdown): GET /api/models · PATCH settings ──▶ backend Curb :8001 ──▶ upstream LLM (Ollama/Groq/Gemini…)
```

- **Chat:** xiaozhi tự gọi gateway `/v1` (LLM nào do dropdown quyết định).
- **Đổi Não:** chọn model 1 lần, áp cho mọi tin (global — không per-conversation).
- **Tools:** xiaozhi nối MCP `:8020` (mika_control · memory_save/list/delete).

## Yêu cầu

- Python 3.11+.
- Node.js 18+ và npm.
- PostgreSQL đang chạy.
- Docker + Docker Compose (xiaozhi server + bridge).
- [`uv`](https://docs.astral.sh/uv/) (chạy MCP server + backend theo docs).
- Ollama nếu dùng provider local mặc định `ollama/qwen3:8b`.

## 1. Cấu hình backend

```bash
cd backend
cp .env.example .env
```

Sửa `backend/.env`:

```dotenv
DATABASE_URL=postgresql+psycopg://<user>:<password>@localhost:5432/<database>
ENCRYPTION_KEY=<fernet-key>
DEFAULT_PROVIDER=ollama
DEFAULT_MODEL=qwen3:8b
OLLAMA_BASE_URL=http://localhost:11434
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
XIAOZHI_GATEWAY_TOKEN=<token-random-43-ky-tu>   # auth gateway /v1 — copy nguyên vào CurbLLM.api_key trong deploy/xiaozhi-server/data/.config.yaml
MIKA_BASE_URL=http://<ip-phone>:8765             # optional — tool mika_control qua MCP
MIKA_TOKEN=<access-token>
```

Tạo khóa mã hóa API key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Dán giá trị được tạo vào `ENCRYPTION_KEY` trong `backend/.env`. Có thể đặt key provider trong `.env`:

```dotenv
GEMINI_API_KEY=
OPENAI_API_KEY=
AI_TIMEOUT_SECONDS=30
```

### Điều khiển điện thoại Mika (tùy chọn)

Tool `mika_control` đi qua **MCP server** (`mcp_server/`, mục 5) — backend không còn API `/api/mika` (GĐ5). Cần `MIKA_BASE_URL` + `MIKA_TOKEN` trong `backend/.env` (mcp_server source env này) và phone chạy app [Mika](https://github.com/wangzan101/Mika) cùng Wi-Fi.

- Phone cần: màn hình sáng (timeout ≥10 phút) + Mika foreground + **Connect through Wi-Fi** bật. Đổi IP (DHCP) → sửa `MIKA_BASE_URL`.
- Bật màn hình: trên phone (Settings → Remote access) hoặc nhờ chat `Bật màn hình điện thoại` (tool hỗ trợ action `wake`/`state`). Wake chỉ gửi lệnh bật màn hình — không vượt màn hình khóa, không nhập PIN.
- Thiếu env → tool trả JSON lỗi (model tự báo), chat thường không ảnh hưởng.

## 2. Cài môi trường Python

Từ thư mục gốc dự án:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

## 3. Khởi tạo database

Tạo database PostgreSQL trước, sau đó chạy migration và seed từ thư mục `backend`:

```bash
cd backend
python -m alembic upgrade head
python -m app.db.seed
```

Trên Windows, khi môi trường ảo đã kích hoạt:

```powershell
cd backend
alembic upgrade head
python -m app.db.seed
```

Lệnh seed tạo người dùng mặc định, provider và model mặc định. Chạy lại seed nhiều lần vẫn an toàn.

## 4. Khởi chạy backend

Mở Terminal thứ nhất. Dùng **đường dẫn venv tuyệt đối** — không cần `source .venv/bin/activate`, tránh lỗi `No module named uvicorn` khi shell chưa kích hoạt venv:

```bash
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/backend
CORS_ORIGINS='http://localhost:5173,http://127.0.0.1:5173' \
  /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

- `--port 8001` — **cổng 8000 là WebSocket của xiaozhi server (Docker)**. Dùng 8000 cho backend sẽ conflict → container xiaozhi không khởi động được (`failed to bind host port0.0.0.0:8000`).
- `--host 0.0.0.0` — **bắt buộc cho dropdown "Đổi Não"**: bridge chạy trong Docker nối về host qua `host.docker.internal` (172.17.0.1); bind `127.0.0.1` sẽ bị *Connection refused* → frontend báo *Không tải được danh sách nhà cung cấp*. ⚠️ `0.0.0.0` mở backend ra cả LAN (backend không có login) — chỉ dùng trên mạng tin cậy.
- `--reload` tự khởi động lại backend khi mã nguồn thay đổi. Nếu frontend chạy cổng khác `5173`, hãy thay địa chỉ trong `CORS_ORIGINS` cho khớp, ví dụ cổng `5175`:

```bash
CORS_ORIGINS='http://localhost:5175,http://127.0.0.1:5175' \
  /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

*(Cách khác: `source .venv/bin/activate` từ thư mục gốc rồi chạy trong CÙNG terminal — `echo $VIRTUAL_ENV` phải trỏ vào `.venv` nếu activation thành công.)*

Backend sau GĐ5 chỉ còn **gateway `/v1` + dropdown Đổi Não** (models/providers/key) — không probe SearXNG/Mika lúc boot nữa.

Địa chỉ kiểm tra:

- API: `http://127.0.0.1:8001`
- Swagger UI: `http://127.0.0.1:8001/docs`
- Provider: `http://127.0.0.1:8001/api/providers`
- Gateway: `POST http://127.0.0.1:8001/v1/chat/completions` (cần header `Authorization: Bearer $XIAOZHI_GATEWAY_TOKEN`)

## 5. Khởi chạy não xiaozhi + MCP server

Chat trên web đi qua **bridge** (`:8010`) → WebSocket **xiaozhi server** (Docker). Chạy 2 lệnh sau, mỗi lệnh một terminal:

```bash
# Terminal A — MCP server (chạy nền, giữ mở): tools mika_control + memory_*
# cần TRƯỚC tin nhắn chat đầu tiên — xiaozhi init MCP lúc WS hello
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/mcp_server
set -a && . ../backend/.env && set +a && uv run python tools.py    # streamable-http :8020/mcp
```

```bash
# Terminal B — xiaozhi server + bridge (Docker, -d chạy nền)
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/deploy/xiaozhi-server
docker compose up -d
```

Kiểm tra nhanh:

```bash
docker ps        # xiaozhi-esp32-server + xiaozhi-bridge = Up
curl -s -X POST localhost:8010/api/chat/stream -H 'Content-Type: application/json' \
  -d '{"message":"xin chào"}' | tail -1     # → {"type":"done", ...}
docker logs xiaozhi-esp32-server | grep 可用工具   # danh sách tool MCP thấy được
```

- **Thứ tự quan trọng:** MCP server phải chạy trước tin nhắn chat đầu tiên (không thì tool bị thiếu trong request → lỗi Groq `tool_use_failed`).
- Backend Curb (mục 4) **bắt buộc** cho chat LLM (xiaozhi gọi gateway `/v1` qua `CurbLLM`) + dropdown Đổi Não — tắt backend thì chat trả lỗi LLM.
- Chi tiết: `docs/XIAOZHI-SETUP.md` §11–12 · `docs/XIAOZHI-API-NOTES.md` §5/§8.

## 6. Khởi chạy Ollama

Nếu dùng provider local mặc định:

```bash
ollama serve
ollama pull qwen3:8b
```

Chạy Ollama trong terminal riêng. Kiểm tra:

```bash
curl http://localhost:11434/api/tags
```

## 7. Khởi chạy frontend

Mở Terminal thứ hai, từ thư mục gốc:

```bash
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/frontend
npm install
npm run dev -- --host 127.0.0.1
```

Frontend mặc định tại:

- `http://localhost:5173`
- `http://127.0.0.1:5173`

- Chat yêu cầu **bridge `:8010` + xiaozhi + backend Curb (mục 4)** đã chạy — `VITE_API_BASE=http://localhost:8010` đã trỏ sẵn trong `frontend/.env.development`.
- Dropdown "Đổi Não" đi qua bridge → backend Curb (`0.0.0.0:8001`).

Chạy ở port tùy chỉnh:

```bash
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/frontend
npm run dev -- --host 127.0.0.1 --port 5175
```

Khi dùng port `5175`, backend phải được khởi động với `CORS_ORIGINS` tương ứng như mục 4.

## 8. Chạy kiểm thử

Backend:

```bash
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/backend
/home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/.venv/bin/python -m pytest -q
```

Frontend build:

```bash
cd frontend
npm run build
```

Frontend smoke test:

```bash
cd frontend
npm run test:smoke
```

⚠️ Smoke (`npm run test:smoke`) đã sửa minimal (GĐ5 T5.6): bỏ mic/voice/chips, không tự spawn backend — **cần bridge `:8010` + Curb `:8001` đang chạy**, chưa lên thì skip. Test MCP server: `cd mcp_server && set -a && . ../backend/.env && set +a && uv run pytest -q` (18 passed).

## Dừng dự án

Nhấn `Ctrl+C` trong terminal backend, MCP server và frontend.

Dừng xiaozhi + bridge (Docker):

```bash
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/deploy/xiaozhi-server
docker compose stop
```

Linux/macOS, nếu cần đóng process theo port:

```bash
kill $(lsof -tiTCP:8001 -sTCP:LISTEN)
kill $(lsof -tiTCP:5173 -sTCP:LISTEN)
```

Thay `5173` bằng port frontend thực tế nếu dùng port khác.
