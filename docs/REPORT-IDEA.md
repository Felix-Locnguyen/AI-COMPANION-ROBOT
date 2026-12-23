# REPORT IDEA — Dự án AI Companion Robot
## "Tận dụng xiaozhi làm não, Mika làm tay chân"

> **Ngày:** 18/12/2026 · **Trạng thái:** Kế hoạch đã chốt sau 3 vòng interview
> **Repo:** `AI-COMPANION-ROBOT` (Felix-Locnguyen)

---

## 1. Tóm tắt ý tưởng (đọc 30 giây là hiểu)

**Ý tưởng cốt lõi:**

> Mình **không tự làm bộ não AI từ đầu nữa**. Thay vào đó, tận dụng **repo xiaozhi**
> (mã nguồn mở, phổ biến, 34.8k star) làm **bộ não** — nó lo nhận giọng nói, trò
> chuyện, tìm kiếm, phát nhạc. Việc gì **phức tạp hơn** (điều khiển điện thoại)
> thì **chuyển cho Mika** — một app AI trên điện thoại Android đã có sẵn khả năng
> thao tác mọi app.

**Nói bằng ví dụ đời thường:**

```
Bạn: "Mở Cài đặt, đọc phiên bản Android dùm tôi"

   xiaozhi (bộ não) nghe hiểu → nhận ra đây là việc PHỨC TẠP
       │
       └──▶ gọi Mika qua 1 nút bấm (MCP tool)
               │
               Mika mở Cài đặt, đọc phiên bản trên điện thoại
               │
               trả kết quả về → xiaozhi nói lại cho bạn bằng giọng Việt
```

**Và ví dụ việc đơn giản:**

```
Bạn: "Hôm nay thời tiết Hà Nội thế nào?"
   xiaozhi tự trả lời (dùng tool tìm kiếm có sẵn) — không cần Mika
```

**Tại sao chọn cách này?**
- **Ít việc hơn**: không phải tự xây bộ não (AgentLoop, prompt, tools…) nữa.
- **Học được**: theo hệ sinh thái xiaozhi — phổ biến, tài liệu nhiều, cộng đồng lớn.
- **Vốn đã có**: code kết nối Mika (`/api/v1`) đã test chạy thật — chỉ cần đổi "nút bấm" sang dạng MCP.

---

## 2. Sơ đồ cấu trúc tổng quát

### 2.1. Kiến trúc TRƯỚC (cũ — "Curb là não")

```
                        ┌──────────────────────────────────────────┐
   Web UI (React) ──────▶                                          │
                        │        BACKEND "CURB" (Python)          │
   Điện thoại ──────────▶        ← TỰ XÂY TỪ ĐẦU →               │
   (Telegram)           │                                          │
                        │  • AgentLoop (tự điều phối AI↔tools)    │
   Nhắc việc ──────────▶  • Web search (tự viết)                  │
   (Triggers)           │  • Memory, ngân sách, nhật ký audit      │
                        │  • Nhận diện giọng nói + đọc giọng nói │
                        └──────────────────┬───────────────────────┘
                                           │ HTTP /api/v1
                                           ▼
                                    ┌─────────────┐
                                    │ Mika (phone) │
                                    └─────────────┘

   ❌ Quá nặng: 1 backend tự làm đủ thứ, phải tự viết & tự bảo trì tất cả
```

### 2.2. Kiến trúc SAU (mới — "xiaozhi là não") ✅ ĐÃ CHỐT

```
╔══════════════════════════════════════════════════════════════════════╗
║                          NGUỒN VÀO (inputs)                         ║
╠══════════════════════════════════════════════════════════════════════╣
║                                                                      ║
║   🎤 py-xiaozhi (phần mềm trên PC)        🌐 Web UI (React)         ║
║      nói vào mic → giọng nói                 gõ tin nhắn → chữ      ║
║   (giai đoạn 1; sau có thể là                (giữ lại, đổi endpoint) ║
║    ESP32 - thiết bị thật)                                          ║
╚═════════════════════════════╤════════════════════════════════════════╝
                              │
                              ▼
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃                    🧠 XIAOZHI SERVER (self-host)                   ┑
┃                    Chạy trên PC của bạn (Docker)                   ┑
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫
┃                                                                    ┃
┃   Nhận tiếng nói ──▶ 🎙️ ASR (nghe)  ◄── local, miễn phí           ┃
┃                         │                                          ┃
┃                         ▼                                          ┃
┃                      🤖 LLM (bộ não suy nghĩ)                     ┃
┃                         │   ◄── API cloud: Qwen / DeepSeek         ┃
┃                         ▼                                          ┃
┃                      🔊 TTS (nói)  ◄── edge-tts, giọng Việt       ┃
┃                                                                    ┃
┗━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛
                           │
          ┌────────────────┼─────────────────────────┐
          │                │                         │
          ▼                ▼                         ▼
 ┌────────────────┐ ┌──────────────────┐  ┌─────────────────────────┐
 │ 🔧 Tool có sẵn │ │ 📞 MCP: mika_    │  │ 🧠 MCP: memory          │
 │ của xiaozhi    │ │    control       │  │    (ghi nhớ)            │
 │                │ │                  │  │                         │
 │ • Tìm kiếm     │ │ Mở app, đọc     │  │ "tôi thích trả lời ngắn"│
 │ • Phát nhạc    │ │ màn hình, thao   │  │ → nhớ cho lần sau      │
 │ • Hỏi đáp      │ │ tác… (việc khó)  │  │                         │
 │ (việc đơn giản)│ │                  │  │ (code Curb chuyển sang) │
 └────────────────┘ └────────┬─────────┘  └─────────────────────────┘
                             │  HTTP REST /api/v1  (Bearer token)
                             ▼
                    ┌─────────────────────┐
                    │  📱 Mika (Android)  │
                    │  Thao tác ĐIỆN THOẠI│
                    │  (việc phức tạp)    │
                    └─────────────────────┘
```

### 2.3. Sơ đồ LUỒNG DỮ LIỆU — 3 đường

```
ĐƯỜNG 1 — Trò chuyện đơn giản (không cần điện thoại)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   Bạn nói/gõ ──▶ xiaozhi (ASR→LLM→TTS) ──▶ trả lời thẳng
                    └ dùng tool built-in: tìm kiếm, nhạc

ĐƯỜNG 2 — Việc phức tạp (điều khiển điện thoại)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   Bạn: "mở Zalo giúp tôi"
   ──▶ xiaozhi nhận ra cần việc khó
        ──▶ gọi MCP tool mika_control(goal="mở Zalo")
             ──▶ MikaClient POST /api/v1/tasks {goal}
                  ──▶ Mika APK chạy trên điện thoại
                       ──▶ kết quả về ──▶ xiaozhi trả lời bằng giọng

ĐƯỜNG 3 — Ghi nhớ (qua lại giữa các lượt)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   Bạn: "tôi thích trả lời ngắn gọn"
   ──▶ LLM gọi MCP memory.save(kind="preference", ...)
        ──▶ lưu vào database
   Lần sau ──▶ LLM gọi memory.list() ──▶ nhớ và trả lời theo ý bạn
```

---

## 3. Giải thích từng thành phần (ngôn ngữ thường)

| Thành phần | Là gì? | Vai trò mới |
|---|---|---|
| **xiaozhi** (`78/xiaozhi-esp32` + server Python) | Dự án mã nguồn mở: thiết bị AI biết nghe & nói | **Bộ não mới** — thay toàn bộ phần "suy nghĩ" của Curb |
| **py-xiaozhi** | Xiaozhi chạy như app trên PC (dùng mic/loa máy tính) | **Thiết bị ảo** để test không cần mua phần cứng |
| **Mika** (`wangzan101/Mika`) | App Android AI, tự thao tác mọi app trên điện thoại | **Tay chân** — y như cũ, giữ nguyên |
| **MCP** | Chuẩn "nút bấm" chuẩn hoá để AI gọi công cụ (Model Context Protocol) | **Cầu nối** để xiaozhi gọi Mika / memory |
| **MikaClient** (`/api/v1`) | Code Python đã viết & test, nói chuyện với Mika | **Giữ nguyên 100%** — chỉ bọc lại thành MCP tool |
| **Web UI** (React) | Trang chat trên trình duyệt | **Giữ lại** — chỉ đổi sang gọi API xiaozhi |
| **Backend Curb** (Python/FastAPI) | Backend tự xây trước đây (236 test) | **Nghỉ hưu** — bỏ gần hết, giữ lại file code cho MCP |

---

## 4. Cái gì SỐNG, cái gì CHẾT

```
   ✅ SỐNG (giữ / tái sử dụng)              ❌ CHẾT (bỏ / retire)
   ─────────────────────────────            ─────────────────────────────
   • MikaClient + /api/v1 (100%)            • AgentLoop, tool_audit, replay
   • MCP mika_control (mới, bọc code cũ)   • Web search tự viết
   • MCP memory (extractor/store/filter      • Nhận diện & đọc giọng (pipeline
     — code cũ chuyển sang)                   Curb: faster-whisper/edge-tts)
   • Web UI React (đổi endpoint)           • Telegram ingress, Triggers
   • Database memories/usage_logs (dùng     • Ngân sách chặn (chỉ giữ log)
     lại, không migration)                  • Nguồn (sources), nhãn trust,
   • Docs, test còn phù hợp                    voice trên web, run_events
```

---

## 5. Lộ trình thực hiện

```
   M1                M2               M3              M4            M5           M6
   ─────────────     ────────────     ───────────     ──────────    ─────────    ──────────
   Deploy            Web UI →         MCP mika_       MCP memory    Retire       ESP32
   xiaozhi           API xiaozhi      control →       (ghi nhớ)     Curb         thật
   server +          (milestone       Mika                              (xóa code   (thay
   cấu hình          ĐẦU tiên)        ⭐ GIÁ TRÍ       ⭐ GIÁ TRÍ      cũ,         py-xiaozhi)
   ⭐ GATE:                                     CHÍNH            CHÍNH        NOTICE
   tiếng Việt                                        (2-3 ngày)   Apache-2.0
   ─────────────     ────────────     ───────────     ──────────    ─────────    ──────────
   3-5 ngày          3-5 ngày         2-3 ngày        2-3 ngày      2-3 ngày     1-2 ngày
```

**Tổng: ~2–3 tuần** · Gate sống còn: **M1 phải nghe hiểu tiếng Việt**

### Cập nhật GĐ4.5 — gateway Đổi Não (2026-12-24)

Backend Curb **không retire hẳn**: vẫn chạy `:8001` nhưng chỉ còn **gateway
OpenAI-compatible `POST /v1/chat/completions`** + **dropdown Đổi Não**
(`GET /api/models`, `PATCH …/settings` → `users.active_model_id`). Chat LLM đi
`bridge → xiaozhi → CurbLLM → gateway → upstream` (Ollama/Groq/Gemini…);
agent/chat/voice/training/mika API cũ đã xóa (GĐ5). Xem `docs/XIAOZHI-API-NOTES.md` §8.

---

## 6. Rủi ro & điểm cần kiểm chứng

| # | Rủi ro | Mức | Cách xử lý |
|---|---|---|---|
| 1 | **ASR (nghe) tiếng Việt chưa chắc tốt** | 🔴 Cao | Test ngay ở M1 — không đạt thì đổi provider ASR khác của server |
| 2 | API stream của xiaozhi có hợp Web UI không | 🟡 Trung | Verify thật ở M2 trước khi sửa frontend |
| 3 | Server xiaozhi có nhận MCP bên ngoài không | 🟡 Trung | Test ở M3 (docs nói có, cần chạy thật) |
| 4 | 2 upstream phải theo dõi (Mika + xiaozhi) | 🟢 Thấp | Áp chiến lược cherry-pick có kiểm soát |
| 5 | Mất dữ liệu cũ | 🟢 Thấp | Bảng DB dùng lại được, không cần migration |

**Cái đã chấp nhận mất:** voice trên web · replay run_events · nguồn/trust UI · Telegram · Triggers · chặn ngân sách.

---

## 7. Điều kiện tiên quyết (không có thì dừng)

1. **M1 pass gate tiếng Việt** — xiaozhi nghe & hiểu đúng tiếng Việt.
2. Server xiaozhi có **API chat streaming** (cho Web UI) và **MCP client** (cho mika_control).
3. Điện thoại Mika cùng mạng LAN với PC, `MIKA_BASE_URL` + `MIKA_TOKEN` hoạt động (đã test ở WP-07).

---

## 8. Phụ lục — từ ngữ dễ hiểu

| Thuật ngữ | Giải thích |
|---|---|
| **ASR** | Nghe — chuyển giọng nói thành chữ (Speech-to-Text) |
| **TTS** | Nói — chuyển chữ thành giọng nói (Text-to-Speech) |
| **LLM** | Mô hình AI suy nghĩ/trả lời (Qwen, DeepSeek…) |
| **MCP** | "Ổ cắm" chuẩn để AI cắm công cụ vào (như USB cho AI) |
| **self-host** | Tự chạy trên máy mình, không thuê cloud của ai |
| **firmware** | Phần mềm nhúng chạy trên chip (ESP32) |
| **REST API** | Cách 2 phần mềm nói chuyện qua HTTP (như `/api/v1`) |
| **stream** | Trả lời phát từng đoạn ngay khi đang soạn (không chờ xong) |
| **Curb** | Tên backend cũ của dự án này (đã nghỉ hưu) |

---

*Nguồn tham khảo:*
- *xiaozhi: github.com/78/xiaozhi-esp32 (MIT) · server: github.com/xinnan-tech/xiaozhi-esp32-server*
- *py-xiaozhi (client PC): github.com/huangjunsen0406/py-xiaozhi (MIT)*
- *Mika: github.com/wangzan101/Mika (Apache-2.0) · Contract REST: backend/app/services/mika/client.py*
- *Chi tiết kỹ thuật: docs/PHONE-OWNERSHIP-ROADMAP.md, docs/ROBOT-MIKA-INTEGRATION.md*
