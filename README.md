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

Tool `mika_control` đi qua **MCP server** (`mcp_server/`, mục 4) — backend không còn API `/api/mika` (GĐ5). Cần `MIKA_BASE_URL` + `MIKA_TOKEN` trong `backend/.env` (mcp_server source env này) và phone chạy app [Mika](https://github.com/wangzan101/Mika) cùng Wi-Fi.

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

## 4. Khởi chạy toàn bộ dự án (1 lệnh)

```bash
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT
./start.sh
```

Script tự chạy theo đúng thứ tự (đã test 2026-12-24):

| # | Thành phần | Cổng | Script làm gì |
|---|---|---|---|
| 1 | Docker: xiaozhi + bridge + SearXNG + Postgres | 8000/8003, 8010, 8888, 5433 | `docker compose up -d` + `docker start` (cái nào đã chạy thì bỏ qua) |
| 2 | Backend (gateway `/v1` + dropdown Đổi Não) | 8001 | uvicorn `0.0.0.0`, log `logs/backend.log` |
| 3 | MCP server (`mika_control` + `memory_*`) | 8020 | `uv run python tools.py` — **phải trước tin nhắn chat đầu** |
| 4 | Frontend (Vite) | 5173 | `npm run dev`, log `logs/frontend.log` |
| 5 | Check Mika (app trên phone) | 8765 | chỉ ping — **bật app Mika trên phone thủ công** |

Mở **http://localhost:5173** là dùng được. Log mọi service nằm ở `logs/`.

- **Idempotent:** cổng nào đang lắng nghe rồi thì bỏ qua → chạy lại bao nhiêu lần cũng an toàn.
- **Thứ tự quan trọng:** backend (gateway `/v1`) và MCP phải sống trước chat đầu tiên (không thì Groq `tool_use_failed`) — script đã sắp đúng.
- **Mika:** script chỉ cảnh báo online/offline. Phone đổi IP DHCP → sửa `MIKA_BASE_URL` ở **2 chỗ** (`backend/.env` + `agent/mika-connection.env`) rồi `kill $(cat logs/mcp.pid) && ./start.sh`.
- Không dùng cổng 8000 cho backend (trùng WebSocket xiaozhi) · `--host 0.0.0.0` bắt buộc cho dropdown Đổi Não (bridge trong container nối qua `host.docker.internal`).
- Chi tiết: `docs/XIAOZHI-SETUP.md` §11–12 · `docs/XIAOZHI-API-NOTES.md` §5/§8.

### Chạy tay từng terminal (nếu muốn debug)

```bash
# Terminal 1 — Backend :8001
cd backend && CORS_ORIGINS='http://localhost:5173,http://127.0.0.1:5173' \
  ../.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8001

# Terminal 2 — MCP :8020 (cần TRƯỚC tin nhắn chat đầu tiên)
cd mcp_server && set -a && . ../backend/.env && set +a && uv run python tools.py

# Terminal 3 — Frontend :5173
cd frontend && npm run dev -- --host 127.0.0.1

# Docker (nếu chưa lên) — xiaozhi + bridge
docker compose -f deploy/xiaozhi-server/docker-compose.yml up -d
```

Kiểm tra nhanh:

```bash
docker ps        # xiaozhi-esp32-server + xiaozhi-bridge = Up
curl -s -X POST localhost:8010/api/chat/stream -H 'Content-Type: application/json' \
  -d '{"message":"xin chào"}' | tail -1     # → {"type":"done", ...}
docker logs xiaozhi-esp32-server | grep 可用工具   # danh sách tool MCP thấy được
```

## 5. Khởi chạy Ollama

Nếu dùng provider local mặc định:

```bash
ollama serve
ollama pull qwen3:8b
```

Chạy Ollama trong terminal riêng. Kiểm tra:

```bash
curl http://localhost:11434/api/tags
```

## 6. Chạy kiểm thử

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

```bash
./stop.sh        # dừng backend + MCP + frontend + xiaozhi/bridge (Docker)
```

Muốn tắt nốt SearXNG/Postgres: `docker stop searxng ai-companion-postgres`.

Log của mọi service nằm ở `logs/` (`backend.log`, `mcp.log`, `frontend.log`).
