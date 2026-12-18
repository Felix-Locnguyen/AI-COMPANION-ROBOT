#!/usr/bin/env python3
"""WP-00 bench: REST /api/v1 vs MCP /mcp trên Mika v0.1.68 (cùng goal).

- REST : POST /api/v1/tasks → poll GET /tasks/{id} đến done/failed/cancelled
- MCP  : tools/call mika_send(text=goal) → (nếu replying) mika_read theo cursor
         đến khi Mika trả lời xong   [0.1.68 đổi contract: không còn mika_run_task]

  python bench.py --n 10 [--goal "..."] [--timeout 180]

Ghi: tools/spike_mika/REPORT.md (p50/p95 + chi tiết từng lượt).
Phone PHẢI awake + Mika foreground trong lúc bench.
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

from mcp_client import MikaMcp, load_conn
from rest_client import TERMINAL as TERMINAL_STATUSES

HERE = Path(__file__).resolve().parent
DEFAULT_GOAL = "mở Cài đặt, đọc phiên bản Android"


def retry(fn, tries: int = 20, wait_s: float = 8.0):
    """Chống phone ngủ giữa bench: lỗi kết nối → thử lại tới `tries` lần
    (~2.5 phút — đủ để người dùng chạm màn hình đánh thức)."""
    import httpx
    last = None
    for i in range(tries):
        try:
            return fn()
        except (httpx.HTTPError, OSError) as e:      # lỗi kết nối/thuộc mạng → retry
            last = e
            print(f"  ! mất kết nối (lần {i+1}/{tries}): {type(e).__name__} — "
                  f"*** CHẠM VÀO MÀN HÌNH PHONE NGAY *** (đợi {wait_s}s)",
                  file=sys.stderr, flush=True)
            time.sleep(wait_s)
    raise last


def pctl(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    k = min(len(s) - 1, max(0, round((p / 100) * (len(s) - 1))))
    return s[k]


# ---------------- REST ----------------

def bench_rest(base: str, token: str, goal: str, n: int, timeout: int) -> list[dict]:
    import httpx
    rows = []
    with httpx.Client(base_url=base, timeout=35.0,
                      headers={"Authorization": f"Bearer {token}",
                               "Content-Type": "application/json"}) as c:
        for i in range(n):
            t0 = time.monotonic()
            r = retry(lambda: c.post("/api/v1/tasks", json={"goal": goal}))
            r.raise_for_status()
            create_ms = (time.monotonic() - t0) * 1000
            task_id = str(r.json().get("task_id") or r.json().get("id") or "")
            status = ""
            while time.monotonic() - t0 < timeout:
                w = retry(lambda: c.post(f"/api/v1/tasks/{task_id}/wait",
                                         json={"timeout_s": 10}))
                w.raise_for_status()
                data = w.json()
                status = str(data.get("status") or "")
                if status in TERMINAL_STATUSES:
                    break
                time.sleep(1)
            total_ms = (time.monotonic() - t0) * 1000
            rows.append({"run": i + 1, "create_ms": round(create_ms),
                         "total_ms": round(total_ms), "status": status or "timeout",
                         "task_id": task_id})
            print(f"  REST #{i+1}: create={create_ms:.0f}ms total={total_ms:.0f}ms "
                  f"status={status}", file=sys.stderr)
    return rows


# ---------------- MCP (0.1.68: mika_send + mika_read) ----------------

def _sc(result: dict) -> dict:
    return result.get("structuredContent") or {}


def bench_mcp(base: str, token: str, goal: str, n: int, timeout: int) -> list[dict]:
    rows = []
    m = MikaMcp(base, token)
    m.init()
    for i in range(n):
        t0 = time.monotonic()
        result = retry(lambda: m.call("mika_send", {"text": goal}))
        send_ms = (time.monotonic() - t0) * 1000
        sc = _sc(result)
        status = "done"
        # mika_send có thể trả sớm với replying=true → đọc tiếp tới khi Mika nói
        if sc.get("replying") or not sc.get("text"):
            deadline = time.monotonic() + timeout
            last_text = sc.get("text") or ""
            while time.monotonic() < deadline:
                time.sleep(1.0)
                r2 = retry(lambda: m.call("mika_read", {
                    "conversation": sc.get("conversation"),
                    "cursor": sc.get("cursor"),
                }))
                sc2 = _sc(r2)
                if sc2.get("cursor"):
                    sc["cursor"] = sc2["cursor"]
                txt = sc2.get("text") or ""
                if txt.strip():
                    last_text = txt
                    sc["text"] = last_text
                    if not sc2.get("replying"):
                        break
            else:
                status = "timeout"
        total_ms = (time.monotonic() - t0) * 1000
        rows.append({"run": i + 1, "create_ms": round(send_ms),
                     "total_ms": round(total_ms), "status": status,
                     "task_id": str(sc.get("conversation") or "")})
        print(f"  MCP #{i+1}: send={send_ms:.0f}ms total={total_ms:.0f}ms "
              f"status={status}", file=sys.stderr)
    return rows


def summarize(name: str, rows: list[dict]) -> dict:
    creates = [r["create_ms"] for r in rows]
    totals = [r["total_ms"] for r in rows]
    return {
        "transport": name,
        "runs": len(rows),
        "create_p50": round(pctl(creates, 50)),
        "create_p95": round(pctl(creates, 95)),
        "total_p50": round(pctl(totals, 50)),
        "total_p95": round(pctl(totals, 95)),
        "statuses": sorted({r["status"] for r in rows}),
        "rows": rows,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--goal", default=DEFAULT_GOAL)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--only", choices=["mcp", "rest"], default=None)
    ns = ap.parse_args()

    base, token = load_conn()
    print(f"# bench vs {base}  n={ns.n} goal={ns.goal!r}", file=sys.stderr)

    summaries = []
    errors = []
    if ns.only in (None, "rest"):
        try:
            summaries.append(summarize(
                "REST /api/v1", bench_rest(base, token, ns.goal, ns.n, ns.timeout)))
        except Exception as e:
            errors.append(f"REST: {type(e).__name__}: {e}")
            print(f"✗ REST bench lỗi: {e}", file=sys.stderr)
    if ns.only in (None, "mcp"):
        try:
            summaries.append(summarize(
                "MCP /mcp (mika_send)", bench_mcp(base, token, ns.goal, ns.n, ns.timeout)))
        except Exception as e:
            errors.append(f"MCP: {type(e).__name__}: {e}")
            print(f"✗ MCP bench lỗi: {e}", file=sys.stderr)

    if not summaries:
        print("Cả hai transport đều lỗi — không có số liệu.", file=sys.stderr)
        raise SystemExit(1)

    lines = ["# WP-00 Benchmark: REST vs MCP (Mika v0.1.68)", "",
             f"- Phone: `{base}` · goal: `{ns.goal}` · n={ns.n}/transport",
             f"- Thời điểm: {time.strftime('%Y-%m-%d %H:%M:%S')}",
             "- Lưu ý: 0.1.68 đổi contract MCP → mika_send/mika_read "
             "(không còn mika_run_task); REST giữ nguyên /tasks.", ""]
    lines += ["| transport | create p50 | create p95 | total p50 | total p95 | statuses |",
              "|---|---|---|---|---|---|"]
    for s in summaries:
        lines.append(
            f"| {s['transport']} | {s['create_p50']} ms | {s['create_p95']} ms "
            f"| {s['total_p50']} ms | {s['total_p95']} ms | {', '.join(s['statuses'])} |")
    lines += ["", "## Chi tiết từng lượt", ""]
    for s in summaries:
        lines.append(f"### {s['transport']}")
        lines += ["", "| # | create_ms | total_ms | status | id |",
                  "|---|---|---|---|---|"]
        for r in s["rows"]:
            lines.append(f"| {r['run']} | {r['create_ms']} | {r['total_ms']} "
                         f"| {r['status']} | `{r['task_id'][:12]}…` |")
        lines.append("")
    if errors:
        lines += ["## Lỗi trong lúc bench", ""]
        lines += [f"- {e}" for e in errors]
        lines.append("")

    if len(summaries) == 2:
        a, b = summaries
        diff = abs(a["total_p50"] - b["total_p50"]) / max(a["total_p50"], 1) * 100
        winner = a if a["total_p50"] <= b["total_p50"] else b
        lines += ["## Kết luận", "",
                  f"- Chênh lệch total p50: **{diff:.0f}%** "
                  f"({'không đáng kể' if diff < 15 else 'có ý nghĩa'}), "
                  f"nhanh hơn: **{winner['transport']}**.",
                  "- Gợi ý: xem §G1 trong `.agent/report.md` (REST đã là transport "
                  "chính của WP-07 — số liệu này để đối chiếu).", ""]
    out = HERE / "REPORT.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n→ ghi {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
