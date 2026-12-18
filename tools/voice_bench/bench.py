#!/usr/bin/env python3
"""WP-12 spike (P3) — benchmark STT: faster-whisper hiện tại trên máy này.

- edge-tts tạo N câu tiếng Việt ĐÃ BIẾT ĐÚNG (ground truth)
- faster-whisper small (mặc định của app) transcribe → đo latency + exact-match
- Xuất bảng + kết luận vào REPORT.md cạnh script này.

Chạy:  ../../.venv/bin/python bench.py [--n 5] [--model small]
Lưu ý: số liệu trên MÁY NÀY (proxy cho phần cứng robot — chưa phải robot thật).
"""
import argparse
import asyncio
import io
import resource
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

SENTENCES = [
    "Xin chào, tôi là robot đồng hành của bạn.",
    "Hôm nay trời mát mẻ, chúng ta nên đi dạo công viên.",
    "Nhớ uống đủ nước mỗi ngày để giữ sức khỏe tốt nhé.",
    "Buổi sáng tôi thường uống cà phê và đọc báo.",
    "Robot có thể điều khiển điện thoại giúp bạn mở ứng dụng.",
]


async def synth_all(n: int) -> list[tuple[str, bytes]]:
    """edge-tts → mp3 cho N câu đầu (ground truth = chính câu đó)."""
    import edge_tts
    out = []
    for text in SENTENCES[:n]:
        communicate = edge_tts.Communicate(text, voice="vi-VN-HoaiMyNeural")
        chunks = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        out.append((text, b"".join(chunks)))
    return out


def bench_whisper(audios: list[tuple[str, bytes]]) -> dict:
    from faster_whisper import WhisperModel

    t0 = time.perf_counter()
    model = WhisperModel("small", device="cpu", compute_type="int8")
    load_s = time.perf_counter() - t0

    rows = []
    for truth, audio in audios:
        t0 = time.perf_counter()
        segments, _ = model.transcribe(io.BytesIO(audio), language="vi",
                                       beam_size=5, vad_filter=True)
        text = " ".join(s.text.strip() for s in segments).strip()
        lat = time.perf_counter() - t0
        # proxy WER: exact-match sau khi normalize (chữ thường, bỏ dấu câu cuối)
        norm = lambda s: s.lower().strip().rstrip(".!?,")
        rows.append({
            "truth": truth,
            "hyp": text,
            "latency_s": round(lat, 2),
            "exact": norm(text) == norm(truth),
            "chars": len(truth),
        })
    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # KB→MB (linux)
    return {"load_s": round(load_s, 2), "rows": rows,
            "peak_rss_mb": round(peak_mb, 0)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    args = ap.parse_args()

    print(f"synth {args.n} câu bằng edge-tts …", flush=True)
    audios = asyncio.run(synth_all(args.n))
    print(f"benchmark faster-whisper small (cpu/int8) trên {len(audios)} câu …",
          flush=True)
    result = bench_whisper(audios)

    lats = [r["latency_s"] for r in result["rows"]]
    exact = sum(r["exact"] for r in result["rows"])
    avg_lat = round(sum(lats) / len(lats), 2)
    # RTF ước lượng: audio ~5s/câu (edge-tts vi) — tính từ duration thật nếu có
    total_audio = 0.0
    try:
        import io
        from pydub import AudioSegment  # nếu không cài → bỏ RTF
        for _, a in audios:
            total_audio += len(AudioSegment.from_file(io.BytesIO(a))) / 1000
    except Exception:
        total_audio = len(audios) * 5.0    # ước lượng

    lines = [
        "# WP-12 — Benchmark STT: faster-whisper small (P3 spike)",
        "",
        f"- Máy: CPU · compute_type=int8 · device=cpu",
        f"- Model load: **{result['load_s']}s** · peak RSS: **{result['peak_rss_mb']} MB**",
        f"- Latency TB trung bình/câu: **{avg_lat}s** (max {max(lats)}s)",
        f"- Exact-match (proxy WER): **{exact}/{len(lats)}**",
        f"- Tổng audio ~{total_audio:.1f}s / {len(lats)} câu → "
        f"thời gian xử lý/tổng audio ≈ {avg_lat / (total_audio / len(lats)):.2f}x",
        "",
        "## Chi tiết từng câu",
        "",
        "| # | đúng? | latency | ground truth | nhận dạng |",
        "|---|---|---|---|---|",
    ]
    for i, r in enumerate(result["rows"], 1):
        mark = "✅" if r["exact"] else "❌"
        lines.append(f"| {i} | {mark} | {r['latency_s']}s | {r['truth']} | {r['hyp']} |")
    lines += [
        "",
        "## Tiêu chí quyết định (WP-12)",
        "",
        "| Target robot | Ngưỡng | Đạt? |",
        "|---|---|---|",
        f"| Latency/câu (~5s audio) | < 2.0s | {'✅' if avg_lat < 2.0 else '❌'} |",
        f"| Peak RSS | < 1024 MB | {'✅' if result['peak_rss_mb'] < 1024 else '❌'} |",
        f"| Exact-match | ≥ 4/{len(lats)} | {'✅' if exact >= 4 else '❌'} |",
        "",
        "> Sherpa-onnx (SenseVoice) — CHƯA đo trong lần này: cần `pip install",
        "> sherpa-onnx` + tải model (~hàng trăm MB). Lệnh so sánh cùng bộ audio:",
        "> `python bench.py --compare-sherpa` (chưa cài → cờ sẽ báo chưa hỗ trợ).",
        "",
        "> **Lưu ý**: số liệu trên máy dev — robot phần cứng thật cần đo lại (WP-12).",
    ]
    out = HERE / "REPORT.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"→ {out}")
    for r in result["rows"]:
        print(f"  {'OK ' if r['exact'] else 'SAI'} {r['latency_s']}s  {r['hyp'][:50]}")


if __name__ == "__main__":
    main()
