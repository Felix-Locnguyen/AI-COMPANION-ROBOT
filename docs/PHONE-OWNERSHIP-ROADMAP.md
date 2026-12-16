# Lộ trình sở hữu riêng tầng điện thoại (Phone Ownership Roadmap)

> Mục tiêu: backend Cube-Bot **tích hợp ổn định** với Mika APK (hôm nay) →
> đến một ngày **sở hữu app phone riêng** (fork/đổi brand) mà backend
> **không phải đổi dòng code nào**.

## Nguyên tắc cốt lõi

**Bạn phụ thuộc vào CONTRACT, không phụ thuộc vào CODE.**

Hợp đồng duy nhất giữa backend và điện thoại là REST `/api/v1`
(xem `backend/app/services/mika/client.py`, đã verify trên phone v0.1.61):

```
GET  /api/v1                     → discovery (capabilities)
POST /api/v1/tasks {goal}        → 201 {task_id, status, ...}
GET  /api/v1/tasks/{id}          → {task_id, status, ...}
POST /api/v1/tasks/{id}/wait     → long-poll đến trạng thái (done|failed|cancelled)
Auth: Authorization: Bearer <token>
```

Bất kỳ app nào nói đúng contract này (Mika APK, fork của bạn, app tự viết)
đều thay thế nhau được — backend Cube-Bot không đổi.

---

## Giai đoạn 1 — Hôm nay: backend → Mika APK (WP-07) ✅

- Cài Mika APK trên phone, bật "Connect through Wi-Fi", lấy `MIKA_BASE_URL` +
  `MIKA_TOKEN` (xem `backend/.env.example`).
- Backend điều khiển điện thoại qua 2 đường:
  - **Tool `phone_control`** trong lượt chat (model tự quyết định khi nào dùng).
  - **Job `mika_run_task`** (`POST /api/tasks`) cho tác vụ dài, có retry/progress.
- Tool **tự ẩn** khi chưa cấu hình (`mika_enabled=false` hoặc thiếu URL/token).
- Test: `backend/tests/test_mika.py`, `test_e2e_phone.py` (e2e với phone thật).

**Việc cần làm để giữ "mỏng" ở ranh giới:**
- Mọi lời gọi điện thoại **chỉ** đi qua `MikaClient` — không rải httpx rải rác.
- Thêm `GET /api/v1` (discovery) vào checklist sau mỗi lần nâng cấp Mika APK
  để bắt đổi contract sớm.

---

## Giai đoạn 2 — Khi backend xong: fork APK riêng (sở hữu product)

Mục tiêu: **bạn sở hữu identity + codebase**, Mika thành *upstream tham khảo*.

1. **Fork ở tag ổn đang test** (hiện tại `v0.1.60` / versionCode 61):
   ```bash
   git clone https://github.com/wangzan101/Mika.git my-phone-app
   cd my-phone-app && git remote add upstream https://github.com/wangzan101/Mika.git
   git checkout v0.1.60        # tag khớp phone đang dùng
   ```
2. **Đổi để thành app riêng** (ít file, ít conflict khi merge):
   - `applicationId` → `com.yourname.xxx` (cài song song Mika gốc được).
   - Tên app + icon + theme (`app/src/main/res/`).
   - **Config mặc định trỏ backend Cube-Bot** (cài app là chạy, không cấu hình tay).
   - Prompt/model mặc định riêng.
3. **Ký release bằng keystore của bạn** (backup keystore — mất = không update được):
   ```bash
   keytool -genkey -v -keystore my-key.jks -keyalg RSA -keysize 2048 \
           -validity 10000 -alias myapp
   ./gradlew assembleRelease
   ```
4. **CI build APK** theo tag (GitHub Actions) → phát hành GitHub Releases
   (sideload — Play Store thường từ chối app dùng accessibility/overlay).
5. Giữ **nguyên test suite upstream** → bắt hồi quy sau mỗi lần hấp thụ code.

### Pháp lý (Apache 2.0 — Mika)

- ✅ Fork, sửa, dùng thương mại, phát hành APK riêng.
- Bắt buộc: giữ `LICENSE` + `NOTICE` (bản quyền wangzan101), ghi rõ đã sửa đổi gì,
  tuân thủ license dependency kèm theo (`licenses/` — có GPL/LGPL → mở source
  phần của bạn là tương thích).
- ⚠️ **Không dùng tên "Mika"** gây hiểu nhầm → đổi thương hiệu riêng.

---

## Giai đoạn 3 — Mika update → xem rồi tự trích xuất (có kiểm soát)

Thực tế: *không thể vừa "không phụ thuộc" vừa hấp thụ code tự động 100%*.
Chiến lược đúng: **fork chủ động, hấp thụ có chọn lọc.**

### Quy trình mỗi khi upstream ra bản mới

```bash
git fetch upstream
git log --oneline v0.1.60..upstream/main      # họ đã đổi gì?
git diff v0.1.60..upstream/main --stat       # module nào bị đụng?
```

| Loại thay đổi | Xử lý |
|---|---|
| Fix bảo mật / fix nhỏ | `git cherry-pick` ngay |
| Feature bạn muốn | Cherry-pick + tự sửa conflict ở phần brand/config của bạn |
| Refactor lớn / UI họ đang làm dở | **Bỏ qua** — chỉ đọc để học pattern |
| Đổi contract `/api/v1` | Đối chiếu `backend/app/services/mika/client.py` → cập nhật client + chạy `test_e2e_phone.py` với phone thật |

### Nguyên tắc để chi phí merge thấp

- **Phần "của bạn" nằm ở vài file ít đụng tới** (branding, default config,
  prompt) → upstream đổi gì cũng không conflict.
- Module upstream "nuốt" vào giữ nguyên càng nhiều càng tốt → merge gần như tự động.
- Ghi `UPSTREAM-MERGE.md` (khi fork): mapping *module Mika ↔ mục đích của bạn*,
  checklist test sau merge (build APK + e2e phone).
- **Chiến lược dài hạn:** fork của bạn **chạy độc lập được kể cả khi Mika dừng
  phát triển**. Hấp thụ upstream là *tùy chọn có kiểm soát*, không phải nghĩa vụ —
  khi chi phí merge > giá trị nhận được → freeze bản ổn định, chỉ nhặt security fix.

---

## Tóm tắt

| | Hôm nay | Sau này |
|---|---|---|
| Tầng phone | Mika APK cài sẵn | APK riêng (fork, brand riêng) |
| Tầng tích hợp | `MikaClient` ↔ `/api/v1` | **Giữ nguyên contract** → app nào nói đúng contract đều dùng được |
| Hấp thụ Mika | — | Fetch → phân loại → cherry-pick có kiểm soát, có test |

## Tham chiếu

- Contract & client: `backend/app/services/mika/client.py`
- Tool trong chat: `backend/app/services/mika/phone_tool.py`
- Job dài: `backend/app/services/mika/tasks.py` + `backend/app/api/tasks.py`
- Tích hợp tổng thể: `docs/ROBOT-MIKA-INTEGRATION.md`
- Dependency backend: `dependency_graph.md`
