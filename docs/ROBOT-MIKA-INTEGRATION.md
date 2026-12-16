# Phân tích tích hợp robot Curb × Android AI agent (Mika)

> **Trạng thái**: Tài liệu phân tích & đề xuất kiến trúc — chưa triển khai.
> **Nguồn tham chiếu**: `repo_clone/Mika` (github.com/wangzan101/Mika, Apache-2.0, v0.1.60), mã nguồn Curb trong repo này (`backend/`, `frontend/`).
> **Liên quan**: `docs/SECURITY-REVIEW.md`.

---

## 1. Tóm tắt điều hành

Mục tiêu: khi người dùng nói lệnh với robot, một **AI agent sẽ điều khiển điện thoại Android** để thực hiện yêu cầu (ví dụ: mở Facebook, đọc số người theo dõi) rồi **trả kết quả bằng giọng nói** — qua robot nếu robot được gọi tên, qua điện thoại nếu điện thoại được gọi tên.

Khuyến nghị chính:

1. **Dùng Mika bản gốc qua API trước, fork/custom sau.** Mika đã có sẵn toàn bộ bộ điều khiển app (AccessibilityService + ADB-over-TLS + virtual display) và agent loop trưởng thành (~2.300 commit). Tự xây lại là lãng phí; fork ngay từ đầu sẽ gánh chi phí duy trì upstream.
2. **Curb FastAPI làm middleware trên LAN** — điểm tập trung duy nhất cho wake-word routing, STT/TTS, LLM và gọi Mika qua **MCP (LAN)** hoặc **REST `/api/v1`** (phương án thay thế).
3. **MVP mô phỏng trước** (browser mic/speaker + FastAPI), rồi đến robot vật lý + wake word local, rồi mới fork Mika (branding "Curb", wake word phía điện thoại). iOS để sau cùng.

Lộ trình 5 pha: **P0** spike chứng minh loop MCP → **P1** MVP mô phỏng → **P2** robot vật lý + KWS → **P3** fork Mika/Curb → **P4** iOS (nghiên cứu).

---

## 2. Giới thiệu

### 2.1 Bài toán

Hệ sinh thái AI đồng hành gồm hai bề mặt:

- **Robot Curb** (repo này): hiện là robot 3D mô phỏng trong browser (Three.js) với backend FastAPI — có giọng nói (STT tiếng Việt faster-whisper, TTS edge-tts), chat đa nhà cung cấp LLM, nhưng **chưa có wake word** và **chưa có phần cứng vật lý**.
- **Điện thoại Android (Mika)**: trợ lý AI on-device có khả năng **điều khiển app** (mở app, đọc UI, gõ/nhấn/swipe) và chạy agent loop với ~130 công cụ.

### 2.2 Hai flow theo yêu cầu

| Flow | Người dùng gọi | Đường đi | Trả lời bằng |
|---|---|---|---|
| **A** | `"Hey Mika…"` (gọi robot) | Robot nhận lệnh → chuyển tới AI agent xử lý (điều khiển phone nếu cần) | **Giọng robot** |
| **B** | `"Hey Curb…"` (gọi AI trên phone) | AI trên phone tự thực hiện trực tiếp | **Giọng điện thoại** |

Ví dụ minh hoạ: *"Mấy người theo dõi Facebook của tôi?"* → agent mở app Facebook trên điện thoại → đọc số người theo dõi → trả dữ liệu → hệ thống trả lời bằng giọng (robot hoặc phone tùy flow).

> **Lưu ý đặt tên**: **Curb** là tên tạm của toàn bộ dự án (robot + hệ sinh thái AI) và được dùng thống nhất trong tài liệu này. Repo tham khảo là **Mika**. Wake word: *"Hey Mika" = robot*, *"Hey Curb" = AI trên điện thoại*.

### 2.3 Phạm vi nền tảng

- **Ưu tiên Android trước** (Accessibility service, UI automation, sideload dễ làm) — iOS để pha sau.
- **MVP mô phỏng trước** — chứng minh toàn bộ loop bằng browser + FastAPI, chưa cần phần cứng robot.

---

## 3. Tổng quan Mika

### 3.1 Mika là gì

Mika (`repo_clone/Mika`) là trợ lý AI **on-device cho Android** (Android 10+, không cần root, user tự mang LLM API key), theo mô tả README: *"say one sentence, and it gets the job done in the background."*

- **Quy mô**: ~2.300 commit, versionCode 61 / v0.1.60 (BETA), hoạt động phát triển liên tục (HEAD 2026-12-13). Apache-2.0.
- **Công nghệ**: Kotlin, Jetpack Compose, Gradle Kotlin DSL; hai module: **`:core`** (agent brain thuần JVM, không phụ thuộc Android) và **`:app`** (host Android).
- **Quan trọng**: Mika **không chứa code robot** (không firmware/ROS/MCU) và **không có wake word** ("Hey Mika" bị hoãn — issue #262 trong `docs/dev/triage-2026-11-18.md`). Đây là app điện thoại thuần.

### 3.2 Kiến trúc xử lý lệnh

```
Chat UI / Voice / Channels (Telegram…) / MCP-CLI / triggers
  └─► FrontDesk (core/frontdesk/) — "lễ tân", chuyển hội thoại thành RunSpec
        └─► TaskService (FGS) → TaskCenter → TaskRun
              └─► AgentLoop (core/agent/AgentLoop.kt)
                    ├─ ModelCaller / ContextBuilder (LLM: OpenAI/Anthropic/Gemini/OpenAI-compat)
                    ├─ ToolDispatcher → ActionExecutor (CỔNG THAO TÁC DUY NHẤT:
                    │     guards → kiểm tra màn hình khóa → approval → thực thi → verify → ghi log)
                    └─ CapabilityProvider → cap/<phone|web|sandbox|…>
```

- **~130 công cụ** (`core/tool/AgentTool.kt`): `phone_tap`, `phone_run`, `phone_collect`, `web_search`, `schedule_task`, `spawn_agent`…
- **Chế độ**: Ask (mặc định, xác nhận thao tác liên quan tiền) vs Autonomous (`core/action/Approval.kt`).

### 3.3 Bộ điều khiển điện thoại (đã trưởng thành)

| Cơ chế | Vai trò | Code |
|---|---|---|
| **AccessibilityService** | Đọc UI tree + ML Kit OCR, tap/type/swipe | `app/cap/phone/a11y/ScreenAccessibility.kt` |
| **ADB-over-TLS tự viết** | Pairing SPAKE2, RSA-2048 — điều khiển qua wireless debugging | `core/device/adb/` (`AdbTls.kt`, `AdbPairing.kt`…) |
| **Shell helper** | ~45 op (input, display, exec, launch) chạy bằng shell-uid | `app/cap/phone/shell/` |
| **Virtual display** | Màn hình ảo riêng cho agent (Android 14+ tách focus) | `app/cap/phone/display/AgentDisplay.kt` |
| **Shizuku / root (tùy chọn)** | Quyền cao hơn khi cần | `ShizukuTransport.kt`, `RootAccess.kt` |
| **Intent** | Mở app/link, alarm, calendar (phụ trợ) | `SystemIntents.kt` |

Setup wizard hướng dẫn user bật từng cơ chế (`app/cap/phone/setup/`, `core/device/shell/PhoneSetupFlow.kt`); có fallback USB.

### 3.4 Điểm tích hợp sẵn có (seams) — quan trọng nhất cho dự án này

Mika đã expose ra ngoài, **không cần fork**:

| Seam | Contract | Ghi chú |
|---|---|---|
| **MCP server** (khuyến nghị) | LAN / USB (adb forward) / remote relay; tools `mika_run_task`, `mika_steer_task`, `mika_task_status`, `mika_device_state`, `mika_wake_device`, `mika_unlock_device` | Token duy nhất `McpSettings` cho LAN/remote/CLI (`docs/dev/remote-mcp.md`); phone tự validate mỗi request |
| **REST `/api/v1`** (thay thế) | `GET /api/v1` (discovery: capabilities, limits) · `POST /api/v1/tasks` {goal, conversation, attachments, request_id} → 201 · `GET /api/v1/tasks` · `GET /api/v1/tasks/{id}` · `POST …/wait` {timeout_s} · `POST …/steer` · `POST …/answer` · `GET /api/v1/device` | `core/remote/RemoteTaskApi.kt` (ROOT = `/api/v1`); auth Bearer token; contract-tested với CLI Python `companions/mika` |
| **Relay gateway** (Go, optional) | Phone dial-out WSS → gateway proxy `/mcp` + `/api/v1` | Chỉ cần khi ra khỏi LAN (`companions/relay/`) — **MVP LAN không cần** |
| **Channels** | Telegram / Discord / WeChat / Slack | Thêm ingress mới = "add a line in `MikaApp.channels`" |
| **Plugins / Skills** | Zip manifest tools / `SKILL.md` | Mở rộng công cụ bằng script + prompt, không đụng code lõi |

### 3.5 Voice trên Mika hiện tại

- **Hold-to-talk** (giữ nút nói) — không phải always-listening: `SystemSpeech` (SpeechRecognizer), `ProviderSpeech` (upload WAV), live ASR (Doubao/Qwen/Fun-ASR), offline **sherpa-onnx** (SenseVoice/Whisper).
- TTS có sẵn; voice call realtime (OpenAI Realtime / Volcengine Ark).
- **Không có wake word** — nên flow B ("Hey Curb" → phone tự nghe) đòi hỏi Phase 3 (fork hoặc đóng góp upstream).

---

## 4. Phân tích khả thi trên Android

### 4.1 Đường pipeline đầy đủ

```
Giọng nói → (KWS wake word) → STT → điều phối (orchestration)
  → điều khiển app (a11y/ADB/Intent) → thu thập kết quả
  → (LLM xử lý) → trả lời bằng giọng (TTS)
```

**Đánh giá từng khâu trên nền Mika + Curb:**

| Khâu | Hiện trạng | Khả thi? |
|---|---|---|
| Wake word | Chưa có ở cả hai phía; KWS local (openWakeWord/Porcupine) + micro luôn bật | ✅ — công nghệ chín, chạy on-device (riêng tư, <300 ms) |
| STT | Curb: faster-whisper local (`backend/app/services/stt.py`, `STT_LANGUAGE=vi`); Mika: sherpa-onnx/provider | ✅ — đã hoạt động |
| Điều phối | Curb `chat_service.py` (LLM + intent) + routing tới Mika | ✅ — cần thêm MCP/REST client |
| Điều khiển app | **Mika đã làm sẵn** (a11y + ADB + virtual display + ActionExecutor guard) | ✅ — điểm mạnh nhất; đã có ~50 app knowledge + eval tasks |
| Thu thập kết quả | Mika trả task result JSON (reply của agent) | ✅ — `GET /tasks/{id}` hoặc MCP status |
| Trả lời giọng | Curb `/api/tts` (edge-tts) → robot phát; hoặc TTS phone | ✅ — đã hoạt động |

### 4.2 Điểm mạnh

1. **Không phải xây bộ điều khiển app từ đầu** — Mika có guard/approval/verify pipeline (`ActionExecutor`) mà thường mất hàng năm mới làm tốt.
2. **Hai transport sẵn có** (MCP + REST) trên cùng một task service — Curb chỉ là client.
3. **Locale tiếng Việt** đã được xử lý tốt bên Curb (STT `vi`, TTS `vi-VN-HoaiMyNeural`, prompt persona tiếng Việt).
4. **Không cần server công khai** — cùng LAN, phone mở local HTTP/MCP server.

### 4.3 Điểm khó

1. **Permission**: user phải tự bật Accessibility service; app tiết kiệm pin OEM (Xiaomi/Huawei) có thể giết service; ADB wireless debugging cần pairing lại sau reboot (Mika có wizard nhưng vẫn là ma sát).
2. **App chống automation**: Facebook/Instagram thay đổi UI thường xuyên, có biện pháp chống bot — kết quả không đảm bảo (xem §8).
3. **Latency tổng**: phone task mất 2–10 s; cần chiến lược "đang làm…" để robot không im lặng vô hạn.
4. **Mika không có wake word** — flow B phải chờ Phase 3.
5. **Curb chưa có auth** (`docs/SECURITY-REVIEW.md`) — khi mở ra LAN phải xử lý token.

**Kết luận khả thi**: ✅ — flow A khả thi ngay với MVP mô phỏng; flow B khả thi nhưng bị chặn bởi wake word phía phone (Phase 3).

---

## 5. So sánh các phương pháp điều khiển Android

| Phương pháp | Độ phủ app | Độ ổn định | Độ phức tạp | Vai trò trong dự án |
|---|---|---|---|---|
| **AccessibilityService** | Cao — đọc UI tree, OCR, tap/type/swipe | Trung bình — phụ thuộc UI từng app; một số app chống a11y | Trung bình (đã có trong Mika) | **Dùng** — cơ chế chính |
| **ADB (wireless debugging) + virtual display** | Rất cao — `input tap`, `screencap`, nearly mọi app, chạy nền trên màn hình ảo | Cao | Cao — pairing SPAKE2, re-pair sau reboot (Mika đã tự viết client) | **Dùng** — cơ chế dự phòng / app chống a11y (đã có trong Mika) |
| **Intent / Deep link** | Thấp — chỉ mở màn hình/app, không đọc/sửa nội dung | Cao | Rất thấp | **Phụ trợ** — mở app trước khi thao tác a11y |
| **Appium / mobile-agent framework** (UIAutomator2, Mobile-Agent…) | Cao | Trung bình — chậm, cần WebDriver server, script brittle | Rất cao | **Không dùng** — trùng lặp với Mika, nặng, không hợp agent runtime |
| **Graph API chính thức** (vd. Facebook) | Giới hạn theo API | Cao (khi được duyệt quyền) | Thấp — gọi HTTP | **Tùy chọn nâng cao** — cho các app có API công khai (xem §8 rủi ro Facebook) |

### Verdict

Câu hỏi thực chất **không phải** "a11y hay ADB" — cả hai đã được Mika tích hợp sẵn và phối hợp qua `ActionExecutor` (mọi thao tác đi qua một cổng có guard/approval/verify: `repo_clone/Mika/core/src/main/kotlin/com/wangzan101/mika/core/action/ActionExecutor.kt`).

- **MVP: dùng Mika bản gốc — không tự build lại app-control stack.** Tự xây lại đồng nghĩa mất đi ~2.300 commit thử nghiệm, eval tasks (`eval/tasks/`), và knowledge ~50 app (`core/resources/knowledge/apps/`).
- **Appium/Mobile-Agent loại trừ**: chậm (seconds mỗi action), cần hạ tầng WebDriver, không có approval pipeline.
- **Intent chỉ phụ trợ**; **Graph API** là lựa chọn thay thế đáng cân nhắc cho Facebook nếu cần độ tin cậy production (thay vì scrape UI).

---

## 6. Kiến trúc tích hợp robot ↔ agent ↔ điện thoại

### 6.1 Các phương án đã cân nhắc

| # | Phương án | Đánh giá |
|---|---|---|
| **(a) Curb FastAPI ↔ Mika MCP (LAN)** | ✅ **Khuyến nghị** — MCP đã có sẵn trong Mika (LAN transport + token `McpSettings`), tool semantics chuẩn (`mika_run_task`…), không cần hạ tầng mới |
| **(b) Curb FastAPI ↔ Mika REST `/api/v1`** | ✅ **Phương án thay thế** — contract đơn giản (`POST /tasks` → `wait`), Python client dễ viết hơn MCP; quyết định sau benchmark P0 |
| (c) WebSocket trực tiếp phone ↔ robot | ❌ Bỏ qua FastAPI → mất điểm tập trung routing/auth/fallback; robot mô phỏng (browser) không có kết nối direct |
| (d) MQTT (broker trung gian) | ❌ Thêm broker + failure mode không cần thiết cho 1 robot + 1 phone cùng LAN; chỉ đáng xem xét khi có nhiều robot/nhiều device sau này |

**Lý do (a) thắng**: (1) không cài thêm hạ tầng; (2) cùng LAN RTT ~1–5 ms — khác biệt latency với REST không đáng kể, nhưng MCP cho trạng thái task chuẩn hóa hơn poll thuần; (3) FastAPI vẫn là **điểm tập trung duy nhất** cho KWS routing, auth, fallback_brain; (4) kết quả → `/api/tts` để robot đọc, progress → frontend Three.js (robot).

### 6.2 Sơ đồ kiến trúc (cả hai flow)

```
                     ┌──────────────────────────────────────────────┐
                     │        ĐIỆN THOẠI ANDROID (Mika bản gốc)     │
                     │  :core AgentLoop → ToolDispatcher            │
                     │  → ActionExecutor (a11y+ADB+virt.display)    │
                     │  MCP server (LAN, token McpSettings)         │
                     │  REST /api/v1 (/tasks, /device)   [fallback] │
                     └──────────────▲────────────────┬──────────────┘
                                    │ MCP (LAN)      │
                 P1+: task/progress │                │ kết quả
                                    │                ▼
┌───────────────────────────────────┴────────────────────────────────┐
│  CURB FastAPI (backend/app/) — middleware LAN / router             │
│  • KWS router: "Hey Mika" → robot path │ "Hey Curb" → phone path   │
│  • services/chat_service.py (8 LLM providers + web tools)          │
│  • MCP client → mika_run_task / mika_task_status / mika_steer_task │
│  • REST fallback → POST /api/v1/tasks (+ wait/steer)               │
│  • services/stt.py (faster-whisper vi) · services/tts.py (edge-tts)│
└───────▲────────────────────────────────────┬───────────────────────┘
        │ /api/stt, /api/tts, /api/chat      │ kết quả giọng
        │                                     ▼
┌───────┴───────────────────────┐   ┌────────────────────────────────┐
│ ROBOT SIDE (MVP = mô phỏng)   │   │ P2: robot vật lý               │
│ Browser mic/speaker           │   │ + KWS local (openWakeWord /    │
│ frontend/js/ — robot Three.js │   │   Porcupine) trên phần cứng    │
│ MediaRecorder → POST /api/stt │   └────────────────────────────────┘
└───────────────────────────────┘
```

### 6.3 Flow A — `"Hey Mika"` (gọi robot, Phase 1+)

```
KWS("Hey Mika") → ghi âm → POST /api/stt → chat_service.py
  → (LLM phân loại intent: cần điều khiển phone?)
  → MCP: mika_run_task("mở Facebook, đọc số người theo dõi")
  → poll mika_task_status  ──progress──► TTS "đang mở Facebook…" (robot nói)
  → task done → kết quả → POST /api/tts → giọng robot:
    "Bạn có 1.234 người theo dõi."
```

### 6.4 Flow B — `"Hey Curb"` (gọi AI trên phone, Phase 3+)

```
Phone-side KWS (sau khi fork Mika, P3) → Mika tự nghe → AgentLoop
  → trả lời trực tiếp bằng giọng phone (TTS sẵn có)
  → Robot idle / hiển thị animation thụ động. Không qua FastAPI.
```

*(P1 có thể mô phỏng: robot vẫn giữ mic nhưng gắn nhãn `target=phone` và phát TTS ra loa phone thay vì loa robot — cần kênh trả kết quả về phone, xem §9.)*

### 6.5 Hợp đồng API/MCP sẽ dùng (đã verify trong code)

**REST (phương án b)** — `repo_clone/Mika/core/.../remote/RemoteTaskApi.kt`, ROOT = `/api/v1`, auth Bearer:

| Endpoint | Method | Payload / Trả về |
|---|---|---|
| `/api/v1` | GET | `{api_version, capabilities[], limits{max_wait_s, max_goal…}}` |
| `/api/v1/tasks` | POST | `{goal, conversation?, attachments?[], request_id?}` → **201** `{task…}` |
| `/api/v1/tasks` | GET | `{tasks[], next_before?}` |
| `/api/v1/tasks/{id}` | GET | trạng thái task |
| `/api/v1/tasks/{id}/wait` | POST | `{timeout_s}` → long-poll, `{changed, …status}` |
| `/api/v1/tasks/{id}/steer` / `/answer` | POST | `{text}` — chen lời / trả lời câu hỏi của agent |
| `/api/v1/device` | GET | trạng thái thiết bị (wake/unlock — bị ẩn khi qua relay mặc định) |

**MCP (phương án a)** — tools: `mika_run_task`, `mika_steer_task`, `mika_task_status`, `mika_device_state`, `mika_wake_device`, `mika_unlock_device`; token: `McpSettings` (cùng token cho LAN/CLI/remote — `docs/dev/remote-mcp.md`).

**Bên Curb**: `/api/chat` (entry), `/api/stt`, `/api/tts` (`backend/app/api/`), pipeline `backend/app/services/chat_service.py`.

---

## 7. Thiết kế định tuyến wake word

### 7.1 Nguyên tắc

- **KWS chạy local, always-on, on-device** — không cloud wake word (riêng tư + latency phát hiện <300 ms).
- Hai cụm từ: **`"Hey Mika"`** → robot; **`"Hey Curb"`** → phone. Bảng quyết định tập trung một chỗ (kiểu `wake_word_route.yaml`): `phrase → target → transport → reply_channel`.
- **Phase 1**: KWS chưa cần thật — mô phỏng bằng nút bấm / nút nói trong browser (đã có `voiceInput.js`), hoặc chạy thử openWakeWord cạnh FastAPI trên máy dev.
- **Phase 2**: KWS thật trên phần cứng robot (mic array).
- **Phase 3**: KWS phía phone (fork Mika) để flow B không cần robot.

### 7.2 Quy tắc route

| Wake word | Đường đi | Người trả lời |
|---|---|---|
| `Hey Mika` | Mic robot → `/api/stt` → `chat_service` → (LLM local **hoặc** MCP → Mika) → `/api/tts` → **loa robot** | Robot |
| `Hey Curb` | P1 (mô phỏng): robot vẫn ghi âm nhưng gắn `target=phone`, kết quả phát ra **loa phone**. P3 thật: KWS trên phone → Mika tự nghe/tự trả | Điện thoại |

### 7.3 Lựa chọn engine KWS (thử ở P0)

| Engine | Ưu | Nhược |
|---|---|---|
| **openWakeWord** | Miễn phí, on-device, dễ train custom phrase | Chính xác tùy model; cần test phrase tiếng Anh/vi |
| **Porcupine** (Picovoice) | Chính xác cao, độ trễ thấp | Trả phí; license theo wake word |
| **sherpa-onnx KWS** | Cùng stack offline với Mika (sherpa-onnx đã bundle) | Cần model KWS phù hợp |

**Khuyến nghị**: thử openWakeWord + Porcupine song song ở P0 trên cùng bộ utterance; chọn theo độ chính xác/latency thực đo.

---

## 8. Rủi ro & hạn chế (và cách giảm thiểu)

| # | Rủi ro | Mức độ | Giảm thiểu |
|---|---|---|---|
| 1 | **Permission Accessibility** — user phải tự bật; app tiết kiệm pin OEM (Xiaomi/Huawei…) giết service | Cao | Wizard của Mika đã hướng dẫn (`app/cap/phone/setup/`); dùng ADB làm dự phòng; checklist onboarding trong tài liệu người dùng |
| 2 | **Facebook chống automation / ToS** — UI đổi thường xuyên, nguy cơ chặn tài khoản, vi phạm điều khoản | Cao | Coi flow Facebook là **demo best-effort**; production cân nhắc **Graph API chính thức** (cần user token); giới hạn tần suất; không hứa độ tin cậy 100% |
| 3 | **Bảo mật tài khoản trên phone** — Mika xin rất nhiều quyền (SMS, calls, calendar, location…) | Cao | Dùng **tài khoản/phone test** cho demo; dựa vào guard `ActionExecutor` + chế độ Ask; không root phone chính; ghi rõ rủi ro trong tài liệu người dùng |
| 4 | **Latency giọng nói** — tổng các khâu có thể vượt kỳ vọng | Trung bình | Ngân sách: KWS <0,5 s + STT <1,5 s + LLM first-token <1,5 s + phone task 2–10 s + TTS <1 s → **<4 s** với chat, **<15 s** với phone task; phát filler "đang làm…" bằng robot; streaming TTS dần; faster-whisper local đã tốt cho `vi` |
| 5 | **Fork Mika lệch upstream** — 2.300+ commit, phát triển nhanh | Trung bình | Fork **sau cùng** (P3), tối thiểu bề mặt fork (chỉ branding + wake word + UX); pin version upstream; rebase định kỳ; cân nhắc contribute wake word upstream (issue #262) |
| 6 | **Curb không auth** — 14 endpoint mở, 1 user mặc định (`docs/SECURITY-REVIEW.md`) | Cao | MVP **bind loopback/LAN-only**; thêm token middleware trước khi expose ra ngoài localhost; không port-forward công khai |
| 7 | **ADB wireless debugging re-pair** — pairing hết hạn/reboot mất kết nối điều khiển | Trung bình | SPAKE2 của Mika lưu state; health-check `GET /api/v1/device` trước khi dispatch; degrade sang a11y-only + báo người dùng |
| 8 | **Mika bản gốc không có wake word** — flow B chưa làm được | Trung bình | Chấp nhận cho MVP; KWS phía robot phủ cả hai cụm từ ở P2; fork ở P3 |
| 9 | **Android background limits** — app bị force-stop, tắt mạng, reboot đầu tiên sau unlock | Trung bình | Đã được Mika xử lý một phần (FGS, boot receiver); cần validate riêng trên device thật (`remote-mcp.md` cũng cảnh báo) |

---

## 9. Lộ trình theo pha

| Phase | Mục tiêu | Công việc chính | Tiêu chí hoàn thành (AC) |
|---|---|---|---|
| **P0 — Research/spike**<br>(1–2 tuần) | Chứng minh loop MCP/REST với Mika stock | • Cài Mika trên phone test, bật LAN MCP + token<br>• Script Python gọi `mika_run_task` / `POST /api/v1/tasks`, đo latency<br>• Thử Facebook via a11y+ADB trên phone test<br>• So sánh KWS: openWakeWord vs Porcupine | Script mở Facebook, đọc một con số, trả kết quả **<10 s**; có bảng đo latency + KWS |
| **P1 — MVP mô phỏng**<br>(3–4 tuần) | Tích hợp Mika stock qua Curb (mô phỏng) | • MCP/REST client trong FastAPI (`chat_service` branch intent "phone task")<br>• Poll status → filler TTS + hiển thị progress trên robot<br>• Wake word mô phỏng (nút browser) — route A<br>• Test: pytest + smoke | Trên browser: nói câu hỏi tiếng Việt → robot điều khiển app trên phone (kèm replay/màn hình phone) → robot **đọc kết quả bằng giọng Việt** |
| **P2 — Robot vật lý + KWS** | Hands-free trên phần cứng | • Chọn platform robot (Pi/Jetson/…) + mic array/speaker<br>• Port pipeline: KWS always-on → STT → FastAPI → TTS<br>• Thêm token auth cho Curb (LAN)<br>• Tối ưu latency end-to-end | Nói `"Hey Mika…"` → toàn loop **<15 s**, không cần chạm tay |
| **P3 — Fork/custom Mika (Curb)** | Branding + flow B thật | • Fork Mika tại tag upstream cố định<br>• Persona/branding "Curb"; KWS phía phone (`"Hey Curb"`)<br>• Robot UX (LED/nhịp hoạt họa); rebase discipline | Phone tự trả lời khi gọi `"Hey Curb"`; fork rebase sạch lên upstream ≥3 lần |
| **P4 — iOS (sau)** | Đánh giá mở rộng | • iOS không có a11y equivalent → hướng tiếp cận: screen relay / API-only / app companion | Decision doc; **không bắt buộc ship** |

### Phụ thuộc & thứ tự

```
P0 (spike MCP + KWS) ──► P1 (MVP mô phỏng) ──► P2 (robot vật lý)
                                │                    │
                                └────────────────────┴──► P3 (fork Mika/Curb) ──► P4 (iOS)
```

---

## 10. Câu hỏi mở

1. **Platform robot P2** đã chọn chưa (Raspberry Pi / Jetson / phone Android làm não robot / ESP+mic)? Ảnh hưởng runtime KWS.
2. **KWS cuối cùng**: openWakeWord (miễn phí) hay Porcupine (trả phí, chính xác hơn)? → quyết sau P0.
3. **Facebook**: chấp nhận demo best-effort (UI automation), hay cần Graph API thật cho production?
4. **Auth Curb**: có cần multi-user/token sớm (trước khi ra LAN) không? (Khuyến nghị: có — trước P2.)
5. **MCP vs REST**: quyết định sau benchmark P0; nếu Python MCP client chưa ổn → fallback (b) REST `/api/v1`, kiến trúc giữ nguyên.
6. **Channel trả kết quả flow B (P1 mô phỏng)**: phone phát loa bằng cách nào khi chưa có fork? (Đề xuất: đẩy TTS file/notification qua task attachment — cần spike nhỏ ở P1.)

---

## 11. Phụ lục

### 11.1 Glossary

| Thuật ngữ | Nghĩa |
|---|---|
| **Wake word** | Cụm từ đánh thức trợ lý (vd. "Hey Mika") |
| **KWS** | Keyword Spotting — nhận diện wake word on-device |
| **a11y / AccessibilityService** | Service Android cho phép đọc/giao tiếp UI của app khác |
| **ADB** | Android Debug Bridge — điều khiển device qua lệnh (wireless debugging ở đây) |
| **MCP** | Model Context Protocol — chuẩn gọi công cụ giữa agent/client |
| **STT / TTS** | Speech-to-Text (nghe) / Text-to-Speech (nói) |
| **Virtual display** | Màn hình ảo cho agent thao tác mà không chiếm màn hình thật |
| **ActionExecutor** | Cổng thực thi thao tác duy nhất của Mika (guard/approval/verify) |
| **Fallback brain** | Bộ trả lời mô phỏng của Curb khi LLM lỗi (chip `MÔ PHỎNG`) |

### 11.2 Endpoint & contract đã tham chiếu

**Mika (phone)** — auth Bearer token (`McpSettings`):
- REST: `GET /api/v1`, `POST|GET /api/v1/tasks`, `GET /api/v1/tasks/{id}`, `POST /api/v1/tasks/{id}/{wait|steer|answer}`, `GET /api/v1/device`
- MCP tools: `mika_run_task`, `mika_steer_task`, `mika_task_status`, `mika_device_state`, `mika_wake_device`, `mika_unlock_device`
- Nguồn: `repo_clone/Mika/core/src/main/kotlin/com/wangzan101/mika/core/remote/RemoteTaskApi.kt`, `repo_clone/Mika/docs/dev/remote-mcp.md`

**Curb (robot)**:
- `POST /api/chat`, `POST /api/stt`, `POST /api/tts`, `GET /api/voice/config`, `GET /health`
- Nguồn: `backend/app/api/`, `backend/app/services/{chat_service,stt,tts,prompts}.py`

### 11.3 Tài liệu Mika nên đọc tiếp

- `repo_clone/Mika/docs/dev/architecture.md` (837 dòng — kiến trúc đầy đủ)
- `repo_clone/Mika/docs/dev/capabilities.md` (điều khiển phone, setup wizard)
- `repo_clone/Mika/docs/dev/voice-input.md` (pipeline voice, chưa có wake word)
- `repo_clone/Mika/docs/dev/roadmap.md` (đã làm / còn thiếu)
- `repo_clone/Mika/docs/dev/remote-mcp.md` (MCP/CLI/relay — contract token)

