# Đặc tả backend: Cube-Bot MK1

Đọc cùng `database.md` (schema) và `code.html` (hành vi gốc).

## 1. Nguyên tắc

- Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL, Pydantic.
- Chiều phụ thuộc: `api → services → providers / models`. Không gọi ngược.
- `api/` không chứa nghiệp vụ. `providers/` không truy cập database.
- API key chỉ nằm ở backend, không xuất hiện trong log hay response.
- Giai đoạn này chưa có đăng nhập: dùng một người dùng mặc định được tạo sẵn.

## 2. Hợp đồng dữ liệu

`POST /api/chat`

```json
// request (conversation_id = null thì tạo phiên mới)
{ "conversation_id": null, "message": "Xin chào" }

// response
{ "conversation_id": 1, "message_id": 2, "reply": "...",
  "postExpression": "happy", "source": "ai" }
```

- `message`: bỏ khoảng trắng thừa, không rỗng, tối đa 2000 ký tự.
- `postExpression`: `idle` | `happy` | `surprised`.
- `source`: `ai` | `fallback`.
- API dùng `postExpression`, database dùng `post_expression`.

## 3. Cấu trúc và nhiệm vụ từng folder

Mỗi folder Python có thêm `__init__.py` (đánh dấu package, để trống).

```
backend/
├── app/
│   ├── main.py
│   ├── core/
│   ├── api/
│   ├── services/
│   │   └── providers/
│   ├── schemas/
│   ├── models/
│   └── db/
├── tests/
├── alembic.ini
├── requirements.txt
└── .env.example
```

### 3.1. `app/main.py`: điểm khởi động

- Tạo app FastAPI, gắn 4 router với tiền tố `/api`.
- Cấu hình CORS theo `CORS_ORIGINS`, đăng ký xử lý lỗi chung.
- Không chứa nghiệp vụ.

### 3.2. `app/core/`: cấu hình và phần dùng chung

```
core/
├── config.py
└── errors.py
```

| File | Nhiệm vụ | Nội dung chính |
|---|---|---|
| `config.py` | Đọc `.env` | Lớp `Settings`, hàm `get_settings()` |
| `errors.py` | Lỗi nghiệp vụ | `NotFoundError` (404), `ModelUnavailableError` (400) |

- Biến môi trường: `DATABASE_URL`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_BASE_URL`, `DEFAULT_PROVIDER`, `DEFAULT_MODEL`, `CORS_ORIGINS`, `AI_TIMEOUT_SECONDS`.
- Thiếu `DATABASE_URL` thì dừng ngay. Thiếu key của provider nào thì chỉ provider đó không dùng được.

### 3.3. `app/api/`: cổng HTTP

```
api/
├── chat.py
├── conversations.py
├── models.py
└── training.py
```

| File | Endpoint | Gọi đến |
|---|---|---|
| `chat.py` | `POST /chat` | `chat_service.send_message()` |
| `conversations.py` | `GET /conversations` | Truy vấn phiên chưa xóa, mới nhất trước |
| | `GET /conversations/{id}/messages` | Tin nhắn từ cũ đến mới |
| | `DELETE /conversations/{id}` | Xóa mềm, ghi `deleted_at` |
| `models.py` | `GET /models` | `model_service.list_available()` |
| | `PATCH /conversations/{id}/settings` | `model_service.set_model()`, body `{ "model_id": 3 }` |
| `training.py` | `POST /messages/{id}/feedback` | Tạo hoặc cập nhật đánh giá, chỉ cho tin `assistant` |
| | `GET /training/export` | Xuất JSONL các cặp hỏi, đáp |

- Chỉ nhận request, kiểm tra bằng schema, gọi xử lý, trả response.
- Truy vấn đọc, ghi đơn giản được viết tại router; có quy tắc nghiệp vụ thì đưa vào `services/`.
- Export: ưu tiên `corrected_reply`; bỏ câu `fallback` và câu bị `-1` chưa sửa.
- Mã lỗi: `404` không tìm thấy, `422` dữ liệu sai, `400` model không dùng được.

### 3.4. `app/services/`: nghiệp vụ

```
services/
├── chat_service.py
├── model_service.py
├── prompts.py
├── fallback_brain.py
└── providers/
```

**`chat_service.py`**: điều phối một lượt chat, hàm `send_message()`:
1. Lấy hoặc tạo phiên chat và settings mặc định.
2. Lưu tin `user`, commit.
3. Lấy `history_limit` tin gần nhất, bỏ các cặp đã trả lời bằng `fallback`.
4. Chọn provider qua `factory`, gọi `generate()`.
5. Nếu `ProviderError`: dùng `fallback_brain`.
6. Lưu tin `assistant` (`source`, `model_id`, `post_expression`; fallback thì `model_id` để trống).
7. Ghi `usage_logs`, kể cả khi lỗi.
8. Trả response.

Không giữ transaction trong lúc chờ AI.

**`model_service.py`**: quản lý việc chọn model.
- `list_available()`: model `chat`, đang bật, provider đã cấu hình.
- `get_settings(conversation_id)`, `set_model(conversation_id, model_id)`.
- Từ chối model không hợp lệ bằng `ModelUnavailableError`.

**`prompts.py`**: system prompt mặc định.
- Chép nguyên văn `systemInstruction` trong `code.html`.
- Prompt trong `conversation_settings` được ưu tiên nếu có.

**`fallback_brain.py`**: trả lời khi AI lỗi.
- Chuyển `localSimulatorBrain` sang Python, giữ nguyên từ khóa, thứ tự và câu trả lời.
- Hàm thuần: không gọi mạng, không truy cập database.

### 3.5. `app/services/providers/`: giao tiếp với AI

```
providers/
├── base.py
├── factory.py
├── gemini.py
├── openai.py
└── ollama.py
```

| File | Nhiệm vụ |
|---|---|
| `base.py` | Interface `AIProvider`, kiểu `AIResult`, lỗi `ProviderError` |
| `factory.py` | `get_provider(name)` trả đúng provider; tên lạ hoặc thiếu key thì báo lỗi |
| `gemini.py` | Gọi Gemini, đổi role `assistant` thành `model` |
| `openai.py` | Gọi OpenAI |
| `ollama.py` | Gọi model chạy trên máy qua `OLLAMA_BASE_URL` |

- Hàm chung: `async generate(model, system_prompt, history, temperature) -> AIResult`.
- `history`: danh sách `{role: 'user'|'assistant', content}`.
- `AIResult`: `reply`, `post_expression`, `input_tokens`, `output_tokens`.
- `ProviderError(message, retryable)`.
- Ép trả JSON `{reply, postExpression}`; `postExpression` lạ thì dùng `idle`.
- Thử lại sau 1, 2, 4 giây, chỉ với timeout, 429, 5xx.
- Không truy cập database.

### 3.6. `app/schemas/`: dữ liệu vào, ra (Pydantic)

```
schemas/
├── chat.py
├── conversation.py
├── model.py
└── feedback.py
```

| File | Lớp | Trường chính |
|---|---|---|
| `chat.py` | `ChatRequest` | `conversation_id`, `message` (1 đến 2000 ký tự) |
| | `ChatResponse` | `conversation_id`, `message_id`, `reply`, `postExpression`, `source` |
| `conversation.py` | `ConversationOut` | `id`, `title`, `created_at` |
| | `MessageOut` | `id`, `role`, `content`, `post_expression`, `source`, `created_at` |
| `model.py` | `ModelOut` | `id`, `name`, `provider` |
| | `SettingsUpdate` | `model_id` |
| `feedback.py` | `FeedbackIn` | `rating` (-1 hoặc 1), `corrected_reply`, `note` |

### 3.7. `app/models/`: bảng database (SQLAlchemy)

Đây là model **dữ liệu**, khác `api/models.py` (endpoint chọn model AI).

```
models/
├── base.py
├── user.py
├── ai_provider.py
├── ai_model.py
├── conversation.py
├── conversation_setting.py
├── message.py
├── message_feedback.py
└── usage_log.py
```

| File | Bảng |
|---|---|
| `base.py` | Lớp `Base` dùng chung |
| `user.py` | `users` |
| `ai_provider.py` | `ai_providers` |
| `ai_model.py` | `models` |
| `conversation.py` | `conversations` |
| `conversation_setting.py` | `conversation_settings` |
| `message.py` | `messages` |
| `message_feedback.py` | `message_feedbacks` |
| `usage_log.py` | `usage_logs` |

- Cột, ràng buộc, index khớp `database.md`.
- `__init__.py` của folder này import đủ các model để Alembic nhìn thấy.

### 3.8. `app/db/`: kết nối và khởi tạo

```
db/
├── session.py
├── seed.py
└── migrations/
    ├── env.py
    ├── script.py.mako
    └── versions/
```

| File | Nhiệm vụ |
|---|---|
| `session.py` | Tạo engine, `SessionLocal`, `get_db()` |
| `seed.py` | Thêm người dùng, provider, model mặc định; chạy lại không trùng |
| `migrations/env.py` | Nối Alembic với `DATABASE_URL` và `Base` |
| `migrations/script.py.mako` | Mẫu file migration |
| `migrations/versions/` | Mỗi lần đổi bảng là một file |

Người dùng mặc định không đăng nhập được: `password_hash` đặt giá trị vô hiệu.

### 3.9. `tests/`: kiểm thử

```
tests/
├── conftest.py
├── test_chat.py
├── test_conversations.py
├── test_models.py
├── test_training.py
└── test_fallback.py
```

| File | Kiểm tra |
|---|---|
| `conftest.py` | Database test riêng, client, provider giả |
| `test_chat.py` | Chat thành công, AI lỗi, dữ liệu sai |
| `test_conversations.py` | Danh sách, tin nhắn, xóa mềm |
| `test_models.py` | Danh sách và đổi model |
| `test_training.py` | Feedback và export |
| `test_fallback.py` | Đúng câu trả lời theo từ khóa |

Không gọi API thật. Database test dùng PostgreSQL như bản chính.

### 3.10. File gốc

| File | Nhiệm vụ |
|---|---|
| `alembic.ini` | Cấu hình Alembic, trỏ đến `app/db/migrations` |
| `requirements.txt` | Thư viện, ghim phiên bản |
| `.env.example` | Đủ tên biến, không có giá trị bí mật |

## 4. Chưa thuộc phạm vi

Đăng nhập, `user_api_keys`, `user_memories`, tài liệu và embedding, `tool_calls`. Các bảng này có trong `database.md` nhưng cây thư mục chưa có file xử lý.

## 5. Prompt giao cho AI

```
Đọc backend.md, database.md và code.html. Tạo backend/ đúng đặc tả.

Làm từng bước, chạy test xong mới sang bước tiếp:
1. config, main, db, models, migration, seed
2. schemas, providers/base, factory, gemini
3. prompts, fallback_brain, chat_service, api/chat
4. api/conversations, model_service, api/models
5. api/training
6. providers/openai, ollama

Ràng buộc:
- Không thêm tính năng ngoài đặc tả, không sửa frontend.
- Không viết API key vào code.
- Kiểm tra tài liệu hiện hành của SDK và tên model trước khi dùng.
- Đặc tả thiếu hoặc mâu thuẫn thì hỏi, không tự đoán.
```