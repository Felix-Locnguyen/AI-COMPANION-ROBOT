# ROADMAP-XIAOZHI — Bảng task theo dõi tiến độ

> **Ý tưởng:** xiaozhi (server self-host) làm **bộ não** — nhận thông tin, xử lý task cơ bản;
> **Mika** xử lý task phức tạp (điều khiển điện thoại) qua MCP tool.
> **Xem chi tiết:** `docs/REPORT-IDEA.md`
>
> **Cách theo dấu:** đánh dấu `[x]` khi xong task · 🔴 = gate (không pass thì dừng/báo lại)
> **Chốt môi trường:** xinnan-tech server · Linux + Docker · LLM key đang có · giữ PostgreSQL · giữ UI · PC trước, board sau

## Tiến độ tổng

- [ ] **GĐ0** — Chuẩn bị (0.5 ngày)
- [ ] **GĐ1** — Nền tảng xiaozhi + GATE tiếng Việt (3–5 ngày) 🔴
- [ ] **GĐ2** — Web UI → API xiaozhi (3–5 ngày)
- [ ] **GĐ3** — MCP `mika_control` ⭐ (2–3 ngày)
- [ ] **GĐ4** — MCP `memory` (2–3 ngày)
- [ ] **GĐ5** — Retire Curb + dọn dẹp (2–3 ngày)
- [ ] **GĐ6** — ESP32 thật (1–2 ngày, sau cùng)

**Critical path:** GĐ1 → GĐ2 → GĐ3 · GĐ4 song song GĐ3 · Tổng ~2–3 tuần

---

## GĐ0 — Chuẩn bị (0.5 ngày)

- [ ] **T0.1** Verify môi trường: Docker + Docker Compose trên Linux, clone `xinnan-tech/xiaozhi-esp32-server`, đọc docs
  - *Output:* repo local, `docker compose up` chạy được (chưa cấu hình)
- [ ] **T0.2** Tập hợp key LLM đang có (Gemini/OpenAI từ `.env` Curb) + tạo branch `feat/xiaozhi-flow`
  - *Output:* key test được, branch tạo xong
- [ ] **T0.3** *(Tùy chọn)* Đặt mua ESP32-S3 song song (ship 1–2 tuần)
  - *Output:* đơn hàng

## GĐ1 — Nền tảng xiaozhi server · 🔴 GATE TIẾNG VIỆT (3–5 ngày)

- [ ] **T1.1** Deploy server bằng Docker Compose trên PC (port, password, DB theo docs)
  - *AC:* server lên, API responds
- [ ] **T1.2** Cấu hình: LLM = key có sẵn · TTS = edge-tts voice vi-VN · ASR = local (FunASR/SenseVoice)
  - *AC:* 3 thành phần log OK
- [ ] **T1.3** Cài **py-xiaozhi** trên PC (client ảo — mic/loa) trỏ về server local
  - *AC:* kết nối, thấy trạng thái LISTENING
- [ ] 🔴 **T1.4** **GATE: nói tiếng Việt** → ASR hiểu đúng → LLM trả lời → TTS nói lại
  - *AC:* **3/5 câu test chính xác, nghe rõ tiếng Việt**
  - *FAIL → đổi provider ASR · vẫn fail → DỪNG, báo lại*
- [ ] **T1.5** Ghi `docs/XIAOZHI-SETUP.md` (deploy, config, port, nâng cấp)
  - *AC:* người khác follow được

## GĐ2 — Web UI → API xiaozhi, giữ nguyên giao diện (3–5 ngày)

- [ ] **T2.1** Nghiên cứu API chat/stream của xinnan-tech (endpoint, auth, SSE/WS, format) — **verify trước khi sửa frontend**
  - *AC:* ghi `docs/XIAOZHI-API-NOTES.md`
- [ ] **T2.2** Sửa frontend: đổi endpoint + parse stream format mới (giữ layout React hiện tại)
  - *AC:* chat web trả lời trôi chảy tiếng Việt
- [ ] **T2.3** Gỡ UI đã chấp nhận mất: nút mic/đọc (voice web), badge nguồn/trust
  - *AC:* không còn element chết trên UI
- [ ] **T2.4** ⚠️ Rà trang phụ thuộc backend cũ (conversations, providers, models, training) → đánh dấu để chốt ở T5.1
  - *AC:* có danh sách trang sống/chết

## GĐ3 — MCP `mika_control` · ⭐ GIÁ TRỊ CHÍNH (2–3 ngày)

- [ ] **T3.1** Scaffold MCP server (SDK Python official `mcp`) trong repo — `mcp_server/`
  - *AC:* server chạy được, list tools
- [ ] **T3.2** Port `MikaClient` + logic `phone_tool` (chờ ≤35s, lỗi trả JSON cho model) → tool `mika_control(goal)`
  - *AC:* unit test với mock HTTP
- [ ] **T3.3** Cấu hình xinnan-tech server kết nối MCP server của mình (stdio/HTTP theo docs)
  - *AC:* server thấy tool `mika_control`
- [ ] **T3.4** ⭐ **E2E**: *"Mở Cài đặt, đọc phiên bản Android"* (text rồi giọng) → LLM gọi tool → Mika chạy thật → trả lời voice
  - *AC:* task Mika done + câu trả lời đúng
- [ ] **T3.5** Test lỗi: Mika offline · sai token · goal rỗng · timeout
  - *AC:* lỗi trả lời rõ ràng, không treo

## GĐ4 — MCP `memory` (2–3 ngày, song song GĐ3)

- [ ] **T4.1** Port `extractor` (rules) + `sensitive` filter + `store` → tools `memory_save/list/delete`
  - *AC:* unit test cũ (`test_memory`) chạy lại được
- [ ] **T4.2** Dùng PostgreSQL hiện tại, bảng `memories` (model sẵn — không migration)
  - *AC:* data giữ nguyên
- [ ] **T4.3** Mô tả tool để LLM tự quyết định khi nào ghi/nhớ
  - *AC:* *"tôi thích trả lời ngắn"* → lưu · *"mật khẩu là 123"* → **bị chặn**
- [ ] **T4.4** E2E: lưu lượt 1 → lượt 2 hỏi lại → LLM nhớ
  - *AC:* pass

## GĐ5 — Retire Curb + dọn dẹp (2–3 ngày)

- [ ] **T5.1** Hỏi/chốt số phận trang web UI phụ thuộc backend cũ (lịch sử chat, providers, models…)
  - *AC:* quyết định ghi vào docs
- [ ] **T5.2** Xóa/retire backend: `agent/`, `jobs/`, `search/`, `usage` budget, `telegram`, `triggers`, voice API, `chat_service`…
  - *AC:* repo gọn — còn frontend + `mcp_server` + docs
- [ ] **T5.3** Usage log dạng đơn giản trong MCP server (mika calls) + server log (LLM) — không chặn budget
  - *AC:* có log xem được
- [ ] **T5.4** Cập nhật README + REPORT-IDEA + PHONE-OWNERSHIP-ROADMAP theo flow mới
  - *AC:* docs nhất quán
- [ ] **T5.5** **NOTICE Apache-2.0** (nợ cũ) + ghi công xiaozhi/py-xiaozhi (MIT) khi copy code
  - *AC:* nghĩa vụ license hoàn tất
- [ ] **T5.6** Dọn test: xóa test code chết, giữ test MCP + frontend
  - *AC:* `pytest` xanh

## GĐ6 — ESP32 thật (1–2 ngày, SAU khi mọi thứ ổn)

- [ ] **T6.1** Flash firmware, đổi WebSocket server trỏ về PC
  - *AC:* device kết nối được
- [ ] **T6.2** Đổi flow test từ py-xiaozhi → ESP32
  - *AC:* voice qua thiết bị thật
- [ ] 🔴 **T6.3** Test wake word tiếng Việt trên phần cứng
  - *AC:* gate cuối · *không đạt → cân nhắc py-xiaozhi làm thiết bị chính*

---

## Rủi ro theo dõi

1. 🔴 **GĐ1 gate tiếng Việt** — lớn nhất, test sớm.
2. 🟡 **API stream + MCP client của xinnan-tech** — verify thật ở T2.1/T3.3.
3. 🟡 **Trang web UI mồ côi** (conversations/providers/models) — chốt ở T5.1.
4. 🟢 **Key LLM** — check quota/region trước khi dùng.

## Cái đã chấp nhận mất

Voice trên web · replay run_events · nguồn/trust UI · Telegram · Triggers · chặn ngân sách · AgentLoop/search/jobs của Curb.
