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

### Kết nối điện thoại Mika (tùy chọn — để chat điều khiển điện thoại)

Điện thoại chạy app [Mika](https://github.com/wangzan101/Mika) cùng Wi-Fi với máy tính, rồi thêm vào `backend/.env`:

```dotenv
MIKA_BASE_URL=http://<ip-phone>:8765      # Mika → Settings → Connect a computer → địa chỉ
MIKA_TOKEN=<access-token>                 # Mika → More → Access token → Copy
```

- Thiếu 2 dòng này → tool `phone_control` bị **ẩn** (chat vẫn chạy bình thường, không điều khiển phone).
- Khi **bật backend**, app tự **probe Mika 1 lần** (log: `Mika OK (…, server vX)` hoặc cảnh báo phone chưa trả lời) — không crash nếu phone đang ngủ; chỉ cần đánh thức phone rồi chat lại.
- Phone cần: màn hình sáng (timeout ≥10 phút) + Mika foreground + Connect through Wi-Fi bật. Đổi IP (DHCP) → sửa lại `MIKA_BASE_URL`.
- Tắt probe lúc boot bằng `MIKA_STARTUP_PROBE=false`.

#### Kích hoạt/bật màn hình Mika

Có 3 cách:

1. **Trên điện thoại:** mở app Mika, vào **Settings → Remote access**, bật **Connect through Wi-Fi** và quyền bật màn hình từ xa. Trên màn hình khóa, cho phép Mika mở thiết bị theo đúng cơ chế Mika yêu cầu; không tự động nhập credential.
2. **Qua API backend:**

```bash
# Kiểm tra trạng thái kết nối và màn hình
curl http://127.0.0.1:8000/api/mika/status

# Gửi yêu cầu bật màn hình
curl -X POST http://127.0.0.1:8000/api/mika/wake
```

3. **Qua chat AI:** yêu cầu `Bật màn hình điện thoại` hoặc `Kiểm tra trạng thái điện thoại`. Tool `phone_control` hỗ trợ action `wake` và `state`; không cần gửi yêu cầu điều khiển nếu chỉ muốn bật màn hình.

Wake chỉ gửi lệnh bật màn hình, không vượt qua màn hình khóa hoặc nhập PIN/mật khẩu. Nếu kết quả là `wake_failed`, hãy đánh thức/xoá khóa tay hoặc tăng timeout màn hình trên điện thoại rồi thử lại.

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

**Khi bật backend, log khởi động sẽ kiểm tra kết nối tự động:**

```
INFO  SearXNG OK (http://localhost:8888)
INFO  Mika OK (http://192.168.1.104:8765, server v0.1.68) — phone_control sẵn sàng
```

- Phone **đang awake** → thấy dòng `Mika OK …` là chat điều khiển điện thoại được ngay.
- Phone **ngủ/chưa bật Wi-Fi** → thấy dòng cảnh báo `Mika không phản hồi …` (backend vẫn chạy bình thường; chỉ cần đánh thức phone rồi gửi lại lệnh — không cần restart).
- Chưa cấu hình `MIKA_BASE_URL`/`MIKA_TOKEN` → thấy `Mika: chưa cấu hình …` (tool `phone_control` bị ẩn).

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
