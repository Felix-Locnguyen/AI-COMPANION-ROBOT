# AI Companion Robot

Ứng dụng mô phỏng robot AI gồm:
- Backend FastAPI, PostgreSQL, SQLAlchemy/Alembic và các provider AI.
- Frontend Vite + vanilla JavaScript + Three.js.

## Yêu cầu

- Python 3.11+.
- Node.js 18+ và npm.
- PostgreSQL đang chạy.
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

Mở Terminal thứ nhất, từ thư mục gốc:

```bash
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT
source .venv/bin/activate
cd backend
CORS_ORIGINS='http://localhost:5173,http://127.0.0.1:5173' python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

`--reload` tự khởi động lại backend khi mã nguồn thay đổi. Nếu frontend chạy cổng khác `5173`, hãy thay địa chỉ trong `CORS_ORIGINS` cho khớp, ví dụ cổng `5175`:

```bash
CORS_ORIGINS='http://localhost:5175,http://127.0.0.1:5175' python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Địa chỉ kiểm tra:

- API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- Provider: `http://127.0.0.1:8000/api/providers`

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

## 6. Khởi chạy frontend

Mở Terminal thứ hai, từ thư mục gốc:

```bash
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/frontend
npm install
npm run dev -- --host 127.0.0.1
```

Frontend mặc định tại:

- `http://localhost:5173`
- `http://127.0.0.1:5173`

Chạy ở port tùy chỉnh:

```bash
cd /home/loc-nguyen/PROJECT/AI/AI-COMPANION-ROBOT/frontend
npm run dev -- --host 127.0.0.1 --port 5175
```

Khi dùng port `5175`, backend phải được khởi động với `CORS_ORIGINS` tương ứng như mục 4.

## 7. Chạy kiểm thử

Backend:

```bash
source .venv/bin/activate
cd backend
python -m pytest -q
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

## Dừng dự án

Nhấn `Ctrl+C` trong terminal backend và frontend.

Linux/macOS, nếu cần đóng process theo port:

```bash
kill $(lsof -tiTCP:8000 -sTCP:LISTEN)
kill $(lsof -tiTCP:5173 -sTCP:LISTEN)
```

Thay `5173` bằng port frontend thực tế nếu dùng port khác.
