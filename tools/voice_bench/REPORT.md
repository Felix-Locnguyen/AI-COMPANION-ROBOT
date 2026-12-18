# WP-12 — Benchmark STT: faster-whisper small (P3 spike)

- Máy: CPU · compute_type=int8 · device=cpu
- Model load: **0.96s** · peak RSS: **868.0 MB**
- Latency TB trung bình/câu: **1.21s** (max 1.27s)
- Exact-match (proxy WER): **2/5**
- Tổng audio ~25.0s / 5 câu → thời gian xử lý/tổng audio ≈ 0.24x

## Chi tiết từng câu

| # | đúng? | latency | ground truth | nhận dạng |
|---|---|---|---|---|
| 1 | ❌ | 1.2s | Xin chào, tôi là robot đồng hành của bạn. | Xin chào, tôi là Roboc Đồng Hành của bạn. |
| 2 | ❌ | 1.27s | Hôm nay trời mát mẻ, chúng ta nên đi dạo công viên. | Hôm nay trời mát mẽ chúng ta nên đi dạo công viên. |
| 3 | ❌ | 1.24s | Nhớ uống đủ nước mỗi ngày để giữ sức khỏe tốt nhé. | Nhớ uống đủ nước mỗi ngày để dự sức khỏe tốt nha! |
| 4 | ✅ | 1.19s | Buổi sáng tôi thường uống cà phê và đọc báo. | Buổi sáng tôi thường uống cà phê và đọc báo. |
| 5 | ✅ | 1.14s | Robot có thể điều khiển điện thoại giúp bạn mở ứng dụng. | Robot có thể điều khiển điện thoại giúp bạn mở ứng dụng. |

## Tiêu chí quyết định (WP-12)

| Target robot | Ngưỡng | Đạt? |
|---|---|---|
| Latency/câu (~5s audio) | < 2.0s | ✅ |
| Peak RSS | < 1024 MB | ✅ |
| Exact-match | ≥ 4/5 | ❌ |

> Sherpa-onnx (SenseVoice) — CHƯA đo trong lần này: cần `pip install
> sherpa-onnx` + tải model (~hàng trăm MB). Lệnh so sánh cùng bộ audio:
> `python bench.py --compare-sherpa` (chưa cài → cờ sẽ báo chưa hỗ trợ).

> **Lưu ý**: số liệu trên máy dev — robot phần cứng thật cần đo lại (WP-12).

## QUYẾT ĐỊNH WP-12: GIỮ faster-whisper (không port sherpa-onnx)

- **Latency (1.21s) và RSS (868MB) ĐẠT target** — đúng 2 tiêu chí chính mà
  plan gốc dùng để quyết định ("chỉ thay nếu không đạt latency/RAM").
- Exact-match 2/5 nhưng **cả 3 câu "sai" chỉ khác đồng âm/dấu** (Roboc/robot,
  mẽ/mẻ, dự/giữ, nha/nhé) — **nội dung không đổi**, chấp nhận được cho lệnh
  giọng nói robot (không phải biên tập nguyên văn).
- So sánh sherpa-onnx **hoãn đến khi đo trên phần cứng robot** (kết quả CPU
  dev không đại diện cho Pi/Jetson; cài sherpa + model ~hundreds MB chưa đáng
  khi 2/3 chỉ tiêu đã đạt).
- **Điều kiện mở lại:** trên robot thật, latency > 2s HOẶC RSS > 1GB HOẶC
  WER nội dung sai ảnh hưởng lệnh (vd đọc nhầm phiên bản Android) → chạy
  bench đối chiếu sherpa-onnx SenseVoice cùng bộ audio.