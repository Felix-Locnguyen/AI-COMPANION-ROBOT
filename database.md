# Database: Cube-Bot MK1 (SIM-01)

## 1. Lựa chọn

**PostgreSQL + pgvector**: dữ liệu quan hệ và vector nằm chung một database.

## 2. Danh sách bảng

| Nhóm | Bảng | Vai trò |
|---|---|---|
| Người dùng | `users` | Tài khoản |
| | `user_api_keys` | API key của người dùng theo nhà cung cấp |
| | `user_memories` | Thông tin robot ghi nhớ về người dùng |
| AI | `ai_providers` | Nhà cung cấp AI |
| | `models` | Model của từng nhà cung cấp |
| Hội thoại | `conversations` | Phiên trò chuyện |
| | `conversation_settings` | Model, prompt, tham số của phiên |
| | `messages` | Tin nhắn |
| | `message_feedbacks` | Đánh giá, sửa câu trả lời |
| | `tool_calls` | Lần AI gọi công cụ |
| Tài liệu (RAG) | `documents` | File tải lên |
| | `document_chunks` | Đoạn văn bản cắt từ tài liệu |
| | `embeddings` | Vector của từng đoạn |
| Thống kê | `usage_logs` | Token, chi phí, độ trễ, lỗi |

## 3. Quan hệ

```mermaid
erDiagram
    users ||--o{ user_api_keys : owns
    users ||--o{ conversations : starts
    users ||--o{ documents : uploads
    users ||--o{ user_memories : has
    users ||--o{ message_feedbacks : gives
    users ||--o{ usage_logs : incurs
    ai_providers ||--o{ models : offers
    ai_providers ||--o{ user_api_keys : accepts
    conversations ||--|| conversation_settings : configures
    conversations ||--o{ messages : contains
    models ||--o{ messages : generates
    messages ||--o{ message_feedbacks : receives
    messages ||--o{ tool_calls : triggers
    documents ||--o{ document_chunks : splits
    document_chunks ||--o{ embeddings : encoded
    models ||--o{ embeddings : creates
    models ||--o{ usage_logs : measured
```

## 4. Schema

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE users (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email          TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,
    display_name   TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE ai_providers (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    base_url   TEXT,
    is_active  BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE models (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider_id   BIGINT NOT NULL REFERENCES ai_providers(id),
    name          TEXT NOT NULL,
    type          TEXT NOT NULL CHECK (type IN ('chat','embedding')),
    input_price   NUMERIC(12,6),  -- USD / 1 triệu token
    output_price  NUMERIC(12,6),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (provider_id, name)
);

CREATE TABLE user_api_keys (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id        BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider_id    BIGINT NOT NULL REFERENCES ai_providers(id),
    encrypted_key  BYTEA NOT NULL,  -- mã hóa, không lưu chữ thường
    key_last4      TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, provider_id)
);

CREATE TABLE conversations (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at  TIMESTAMPTZ  -- xóa mềm
);

CREATE TABLE conversation_settings (
    conversation_id  BIGINT PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    model_id         BIGINT NOT NULL REFERENCES models(id),
    system_prompt    TEXT,
    temperature      REAL NOT NULL DEFAULT 0.7,
    history_limit    INT NOT NULL DEFAULT 8,
    use_memory       BOOLEAN NOT NULL DEFAULT TRUE,
    use_documents    BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE messages (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id  BIGINT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    model_id         BIGINT REFERENCES models(id),
    role             TEXT NOT NULL CHECK (role IN ('user','assistant','tool')),
    content          TEXT NOT NULL,
    post_expression  TEXT CHECK (post_expression IN ('idle','happy','surprised')),
    source           TEXT CHECK (source IN ('ai','fallback')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE message_feedbacks (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    message_id       BIGINT NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    user_id          BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rating           SMALLINT CHECK (rating IN (-1, 1)),
    corrected_reply  TEXT,
    note             TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (message_id, user_id)
);

CREATE TABLE tool_calls (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    message_id  BIGINT NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    tool_name   TEXT NOT NULL,
    arguments   JSONB NOT NULL DEFAULT '{}',
    result      JSONB,
    status      TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending','success','error')),
    latency_ms  INT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE documents (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id       BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    file_name     TEXT NOT NULL,
    storage_path  TEXT NOT NULL,
    mime_type     TEXT,
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','processing','ready','error')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE document_chunks (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id  BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index  INT NOT NULL,
    content      TEXT NOT NULL,
    token_count  INT,
    metadata     JSONB,  -- số trang, tiêu đề mục
    UNIQUE (document_id, chunk_index)
);

CREATE TABLE embeddings (
    id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chunk_id  BIGINT NOT NULL REFERENCES document_chunks(id) ON DELETE CASCADE,
    model_id  BIGINT NOT NULL REFERENCES models(id),
    vector    VECTOR(768) NOT NULL,  -- đổi theo model embedding
    UNIQUE (chunk_id, model_id)
);

CREATE TABLE user_memories (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id            BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    content            TEXT NOT NULL,
    source_message_id  BIGINT REFERENCES messages(id) ON DELETE SET NULL,
    is_active          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE usage_logs (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id        BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    model_id       BIGINT NOT NULL REFERENCES models(id),
    message_id     BIGINT REFERENCES messages(id) ON DELETE SET NULL,
    input_tokens   INT NOT NULL DEFAULT 0,
    output_tokens  INT NOT NULL DEFAULT 0,
    cost_usd       NUMERIC(12,6),
    latency_ms     INT,
    status         TEXT NOT NULL CHECK (status IN ('success','error')),
    error_message  TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ON conversations (user_id, created_at);
CREATE INDEX ON messages (conversation_id, id);
CREATE INDEX ON tool_calls (message_id);
CREATE INDEX ON usage_logs (user_id, created_at);
CREATE INDEX ON user_memories (user_id) WHERE is_active;
CREATE INDEX ON embeddings USING hnsw (vector vector_cosine_ops);
```

## 5. Thứ tự triển khai

1. **Chat:** `users`, `ai_providers`, `models`, `conversations`, `conversation_settings`, `messages`
2. **Vận hành:** `user_api_keys`, `usage_logs`, `message_feedbacks`
3. **Nâng cao:** `user_memories`, `documents`, `document_chunks`, `embeddings`, `tool_calls`

## 6. Lưu ý

- Khóa mã hóa API key để trong biến môi trường, không để trong database.
- Mọi truy vấn phải lọc theo `user_id`, kể cả khi tìm kiếm vector.
- Số chiều vector phải khớp model embedding; đổi số chiều thì phải tạo lại embedding.