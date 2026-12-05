# Task: Backend Cube-Bot MK1 — checklist thực hiện

Đọc kèm: `backend.md` (đặc tả), `database.md` (schema), `cau_truc_du_an.md`.
Quy ước: làm xong một pha → chạy đúng lệnh kiểm tra → mới sang pha sau.

Trạng thái: `[x]` xong · `[ ]` chưa làm

---

## Pha 0 — Môi trường ✅

- [x] `backend/requirements.txt` — danh sách ghim phiên bản
- [x] `backend/.env` — DATABASE_URL, key rỗng, DEFAULT_PROVIDER/MODEL, CORS
- [x] `backend/.env.example`, `backend/pytest.ini`
- [x] venv `.venv` + cài 21 gói (fastapi 0.165.2, sqlalchemy 2.1.10, google-genai 3.7.0, openai 3.65.0, ollama 0.6.5, tenacity 9.1.4, psycopg 3.3.9, alembic 1.20.1, pytest 9.2.0…)
- [x] Database `AI-COMPANION-ROBOT` + `AI-COMPANION-ROBOT_test` — kết nối OK
- [x] `.env` nằm trong `.gitignore`

**Kiểm tra:** kết nối cả 2 DB bằng URL trong `.env`.

---

## Pha 1 — Nền tảng ✅

- [x] `app/core/config.py` — `Settings` (thiếu DATABASE_URL → dừng ngay), `get_settings()`
- [x] `app/core/errors.py` — `NotFoundError` (404), `ModelUnavailableError` (400)
- [x] `app/models/` — 9 file: `base`, `user`, `ai_provider`, `ai_model`, `conversation`,
      `conversation_setting`, `message`, `message_feedback`, `usage_log` + `__init__`
      (khớp `database.md`: BigInteger identity, CHECK, index, REAL temperature)
- [x] `app/db/session.py` — engine, `SessionLocal`, `get_db()`
- [x] `app/db/seed.py` — user mặc định (`password_hash = !disabled`), 3 provider, 3 model; idempotent
- [x] `app/main.py` — FastAPI + CORS + handler 404/400 (chưa có router)
- [x] Alembic: `alembic init`, `env.py` nối Settings + Base, migration `02273745ec8d_init`

**Kiểm tra:**
```bash
alembic upgrade head && alembic check     # No new upgrade operations
python -m app.db.seed                     # 2 lần → không trùng
psql → 8 bảng; uvicorn app.main:app → /openapi.json 200
```

---

## Pha 2 — Hợp đồng dữ liệu + Provider đầu ✅

- [x] `app/schemas/chat.py` — `ChatRequest.clean_message()` (strip, rỗng, ≤2000), `ChatResponse`
- [x] `app/schemas/conversation.py` — `ConversationOut`, `MessageOut` (from_attributes)
- [x] `app/schemas/model.py` — `ModelOut`, `SettingsUpdate`, `SettingsOut`
- [x] `app/schemas/feedback.py` — `FeedbackIn` (rating Literal[-1,1]), `FeedbackOut`
- [x] `app/services/providers/base.py` — `AIResult`, `ProviderError(retryable)`,
      `parse_ai_reply()` (JSON ép, postExpression lạ → idle), `retrying()` tenacity 1→2→4s,
      `AIProvider.generate(model, system_prompt, history, temperature)`
- [x] `app/services/providers/factory.py` — `is_configured()`, `get_provider()` (thiếu key → lỗi)
- [x] `app/services/providers/gemini.py` — google-genai SDK, `assistant → model`,
      responseSchema JSON, classify: timeout/429/5xx retryable
- [x] Sửa comment lỗi encoding ở `schemas/chat.py` (U+FFFD → "dùng")

**Kiểm tra:** script import + validate schemas + factory (6/6 PASS).

---

## Pha 3 — Lát cắt chat dọc ✅

- [x] `app/services/prompts.py` — `DEFAULT_SYSTEM_PROMPT` chép nguyên văn từ `code.html`,
      `build_system_prompt()` ưu tiên `conversation_settings.system_prompt`
- [x] `app/services/fallback_brain.py` — chuyển `localSimulatorBrain`, giữ nguyên
      từ khóa/thứ tự/câu trả lời; hàm thuần
- [x] `app/services/chat_service.py` — `send_message()` 8 bước:
      tạo/lấy phiên → lưu user + commit → đọc history + commit (thả transaction
      trước khi chờ AI) → factory.generate() → lỗi thì fallback → lưu assistant
      (fallback: model_id NULL) → usage_logs (kể cả lỗi) → trả response
- [x] `app/api/chat.py` — `POST /api/chat`; ValueError → 422
- [x] `app/main.py` — gắn `chat_api.router` prefix `/api`
- [x] `tests/conftest.py` — DB test `AI-COMPANION-ROBOT_test`, drop/create mỗi test,
      fixture `client` (override `get_db`), `FakeProvider`, `fake_ai`
- [x] `tests/test_chat.py` — 7 test:
      tạo phiên · ghép history (kết thúc bằng tin hiện tại) · 404 phiên lạ ·
      422 rỗng · 422 >2000 · strip · fallback (source, model_id NULL, usage error)
- [x] `tests/test_fallback.py` — 5 test: 4 nhánh từ khóa + thứ tự nhánh + chữ hoa

**Kiểm tra:**
```bash
pytest -q        # kỳ vọng 12 passed
alembic check    # không đổi schema
```

---

## Pha 4 — Hội thoại + chọn model ⬜

- [ ] `app/api/conversations.py` — `GET /conversations` (chưa xóa, mới nhất trước),
      `GET /conversations/{id}/messages` (cũ → mới), `DELETE` (xóa mềm `deleted_at` → 204)
- [ ] `app/services/model_service.py` — `list_available()` (chat + active + provider có cấu hình),
      `get_settings()`, `set_model()` (sai → `ModelUnavailableError` → 400)
- [ ] `app/api/models.py` — `GET /models`, `PATCH /conversations/{id}/settings`
- [ ] `tests/test_conversations.py` — list mới nhất trước · loại đã xóa ·
      messages đúng thứ tự · 404 · xóa mềm giữ dữ liệu
- [ ] `tests/test_models.py` — list đúng (loại provider thiếu key) · PATCH OK ·
      model lạ/inactive → 400 · conversation lạ → 404

---

## Pha 5 — Huấn luyện ⬜

- [ ] `app/api/training.py` — `POST /messages/{id}/feedback` (chỉ tin `assistant`,
      upsert theo unique `message_id+user_id` → 422 nếu rating sai, 404 nếu không phải assistant),
      `GET /training/export` (JSONL `{"message_id","input","output"}`:
      ưu tiên `corrected_reply`, bỏ câu fallback, bỏ `-1` chưa sửa)
- [ ] `tests/test_training.py` — tạo + cập nhật feedback · 404 tin user/lạ ·
      422 rating 0 · export đúng bộ lọc

---

## Pha 6 — Provider còn lại ⬜

- [ ] `app/services/providers/openai.py` — OpenAI SDK, JSON mode, classify lỗi
- [ ] `app/services/providers/ollama.py` — Ollama SDK qua `OLLAMA_BASE_URL`, format json
- [ ] Smoke test có mock httpx/SDK (không gọi API thật)

**Lưu ý:** đến Pha 6 mới đổi model sang openai/ollama được
(`factory.get_provider` import hoãn — trước đó `GET /models` đã lọc đúng vì key rỗng).

---

## Quyết định thiết kế (đã chốt)

| Quyết định | Lý do |
|---|---|
| SQLAlchemy sync, provider async | đơn giản; commit trước khi `await` → không giữ transaction lúc chờ AI |
| SDK chính hãng (google-genai, openai, ollama) + tenacity 1→2→4s | theo `requirements.txt`; chỉ timeout/429/5xx retryable |
| Key chỉ qua `.env`, truyền bằng header/SDK | không lộ trong log/response |
| Sai JSON → `ProviderError` → fallback | đúng đặc tả §3.5 |
| Test: PostgreSQL `AI-COMPANION-ROBOT_test` + FakeProvider | không gọi API thật |

## Điểm chưa thuộc phạm vi (`backend.md` §4)

Đăng nhập · `user_api_keys` · `user_memories` · documents/embeddings · `tool_calls`.
Package đã cài sẵn nhưng chưa dùng: pgvector, pypdf, python-docx, python-multipart,
cryptography, argon2-cffi.
