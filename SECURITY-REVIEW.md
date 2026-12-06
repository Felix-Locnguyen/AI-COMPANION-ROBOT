# Tổng hợp rà soát dự án

Ngày rà soát: 2026-12-06

## Kết luận nhanh

Dự án hiện chạy tốt ở mức kiểm thử: backend 53/53 test và frontend build/smoke 5/5 test đều pass. Có một rủi ro bảo mật mức HIGH và bốn lỗi race/state ở frontend mức MEDIUM cần xử lý trước khi triển khai công khai hoặc dùng với nhiều người.

## Security findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟠 HIGH | backend/app/main.py; backend/app/api/providers.py; backend/app/api/conversations.py; backend/app/api/training.py | main.py 36-40; providers.py 13-29; conversations.py 15-40; training.py 47-70 | Không xác thực/phân quyền; router dùng chung một người dùng mặc định, cho phép client truy cập và thay đổi dữ liệu/key/hội thoại nếu backend công khai | 9/10 |

### Khuyến nghị bảo mật

- Bổ sung xác thực cho tất cả router API.
- Kiểm tra quyền sở hữu conversation, API key và dữ liệu training theo từng người dùng.
- Không bind backend ra `0.0.0.0` nếu chưa có authentication. Dùng loopback cho cấu hình máy cá nhân.
- Giữ CORS như một lớp trình duyệt, không coi CORS là cơ chế xác thực.
- Kiểm tra lại cách seed default user và tách tenant dữ liệu nếu hệ thống mở rộng đa người dùng.

## High-confidence code issues

| # | Severity | File | Lines | Issue | Confidence |
|---|----------|------|-------|-------|------------|
| 1 | MEDIUM | frontend/js/chat/chatController.js | 46 | Nút quick prompt vẫn hoạt động khi một yêu cầu chat đang chạy, cho phép hai request đồng thời và conversation_id có thể race | 9/10 |
| 2 | MEDIUM | frontend/js/chat/chatController.js | 20 | Bấm xóa log trong lúc request đang chạy không vô hiệu response cũ, có thể phục hồi phiên vừa xóa | 9/10 |
| 3 | MEDIUM | frontend/js/chat/chatController.js | 38 | Đánh dấu model đã áp dụng trước khi PATCH thành công; nếu PATCH thất bại, model không được retry | 9/10 |
| 4 | MEDIUM | frontend/js/chat/modelSelector.js | 22 | Refresh danh sách model có thể hoàn thành sai thứ tự và ghi đè dropdown bằng trạng thái key cũ | 8/10 |

### Khuyến nghị sửa frontend

- Thêm request-generation/token và guard khóa mọi control tạo request khi đang gửi.
- Khi clear history, tăng generation/cancel response cũ và bỏ qua kết quả stale.
- Chỉ cập nhật `appliedModelId` sau khi PATCH thành công; giữ trạng thái failed/pending để retry.
- Thêm request generation cho `loadModels()` để response cũ không ghi đè refresh mới nhất.

## Kiểm thử đã chạy

- Backend: `cd backend && .venv/bin/python -m pytest` → 53 tests passed.
- Frontend build: `npm --prefix frontend run build` → passed; có cảnh báo CJS API deprecated và chunk-size warning.
- Frontend smoke: `npm --prefix frontend run test:smoke` → 5 tests passed.
- Python compile/syntax đã được kiểm tra trước commit backend gần nhất.

## Lưu ý không phải lỗi hiện tại

- Cảnh báo bundle lớn/chunk-size của Vite nên theo dõi hiệu năng, không phải lỗi runtime đã tái hiện.
- Cảnh báo API deprecated trong build công cụ nên pin/upgrade tooling sau khi kiểm tra compatibility.
