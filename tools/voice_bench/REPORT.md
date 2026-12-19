# WP-12 — Benchmark STT: faster-whisper small (P3 spike)

- Máy: CPU · compute_type=int8 · device=cpu
- Model load: **1.02s** · peak RSS: **857.0 MB**
- Latency TB trung bình/câu: **1.1s** (max 1.2s)
- Exact-match (proxy WER): **3/5**
- Tổng audio ~25.0s / 5 câu → thời gian xử lý/tổng audio ≈ 0.22x

## Chi tiết từng câu

| # | đúng? | latency | ground truth | nhận dạng |
|---|---|---|---|---|
| 1 | ✅ | 1.2s | Xin chào, tôi là robot đồng hành của bạn. | Xin chào, tôi là robot đồng hành của bạn. |
| 2 | ❌ | 1.02s | Hôm nay trời mát mẻ, chúng ta nên đi dạo công viên. | Hôm nay trời mát mẽ chúng ta nên đi dạo công viên. |
| 3 | ❌ | 1.13s | Nhớ uống đủ nước mỗi ngày để giữ sức khỏe tốt nhé. | Nhớ uống đủ nước mỗi ngày để dự sức khỏe tốt nha! |
| 4 | ✅ | 1.09s | Buổi sáng tôi thường uống cà phê và đọc báo. | Buổi sáng tôi thường uống cà phê và đọc báo. |
| 5 | ✅ | 1.05s | Robot có thể điều khiển điện thoại giúp bạn mở ứng dụng. | Robot có thể điều khiển điện thoại giúp bạn mở ứng dụng. |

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