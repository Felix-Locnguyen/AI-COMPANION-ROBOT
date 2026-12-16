#!/usr/bin/env python3
"""WP-00 bench: so sánh MCP vs REST trên cùng kịch bản (theo plan).

  python bench.py --n 10 [--goal "mở Cài đặt, đọc phiên bản Android"] [--timeout 120]

Mỗi lượt (per transport):
  - create_ms: submit → nhận task id
  - total_ms : submit → status terminal (done|failed|cancelled)
Ghi kết quả vào tools/spike_mika/REPORT.md (p50/p95 + kết luận gợi ý).
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import httpx

from mcp_client import MikaMcp, load_conn
from rest_client import TERMINAL

HERE = Path(__file__).resolve().parent
DEFAULT_GOAL = "mở Cài đặt, đọc phiên bản Android"


def pctl(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    k = min(len(s) - 1, max(0, round((p / 100) * (len(s) - 1))))
    return s[k]


def mika_run(mcp: MikaMcp, goal: str) -> str:
    result = mcp.call("mika_run_task", {"goal": goal})
    text = "".join(c.get("text", "") for c in result.get("content", [])
                   if isinstance(c, dict))
    # text có thể là JSON mô tả task — trích id lenient
    try:
        data = json.loads(text)
        for key in ("task_id", "id"):
            if isinstance(data, dict) and data.get(key):
                return str(data[key])
    except (json.JSONDecodeError, TypeError):
        pass
    import re
    m = re.search(r'"(?:task_id|id)"\s*:\s*"([^"]+)"', text)
    if m:
        return m.group(1)
    raise RuntimeError(f"không trích được task id từ: {text[:200]}")


def mika_status(mcp: MikaMcp, task_id: str) -> str:
    result = mcp.call("mika_task_status", {"task_id": task_id})
    text = "".join(c.get("text", "") for c in result.get("content", [])
                   if isinstance(c, dict))
    try:
        data = json.loads(text)
        if isinstance(data, dict) and data.get("status"):
            return str(data["status"])
    except (json.JSONDecodeError, TypeError):
        pass
    return text.strip()[:40]


def bench_mcp(base: str, token: str, goal: str, timeout: int) -> list[dict]:
    mcp = MikaMcp(base, token)
    mcp.init()
    rows = []
    for i in range(n_runs):
        t0 = time.monotonic()
        task_id = mika_run(mcp, goal)
        create_ms = (time.monotonic() - t0) * 1000
        status = ""
        while time.monotonic() - t0 < timeout:
            status = mika_status(mcp, task_id)
            if status in TERMINAL:
                break
            time.sleep(1.0)
        total_ms = (time.monotonic() - t0) * 1000
        rows.append({"run": i + 1, "create_ms": round(create_ms),
                     "total_ms": round(total_ms), "status": status,
                     "task_id": task_id})
        print(f"  MCP #{i+1}: create={create_ms:.0f}ms total={total_ms:.0f}ms "
              f"status={status}", file=sys.stderr)
    return rows


def bench_rest(base: str, token: str, goal: str, timeout: int) -> list[dict]:
    c = httpx.Client(base_url=base, timeout=35.0,
                     headers={"Authorization": f"Bearer {token}",
                              "Content-Type": "application/json"})
    rows = []
    for i in range(n_runs):
        t0 = time.monotonic()
        r = c.post("/api/v1/tasks", json={"goal": goal})
        r.raise_for_status()
        create_ms = (time.monotonic() - t0) * 1000
        task_id = str(r.json().get("id") or r.json().get("task_id") or "")
        status = ""
        while time.monotonic() - t0 < timeout:
            w = c.post(f"/api/v1/tasks/{task_id}/wait", json={"timeout_s": 10})
            w.raise_for_status()
            data = w.json()
            status = str(data.get("status") or "")
            if status in TERMINAL:
                break
        total_ms = (time.monotonic() - t0) * 1000
        rows.append({"run": i + 1, "create_ms": round(create_ms),
                     "total_ms": round(total_ms), "status": status,
                     "task_id": task_id})
        print(f"  REST #{i+1}: create={create_ms:.0f}ms total={total_ms:.0f}ms "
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
    global n_runs
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--goal", default=DEFAULT_GOAL)
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--only", choices=["mcp", "rest"], default=None)
    ns = ap.parse_args()
    n_runs = ns.n

    base, token = load_conn()
    print(f"# bench vs {base}  n={n_runs} goal={ns.goal!r}", file=sys.stderr)

    summaries = []
    if ns.only in (None, "mcp"):
        summaries.append(summarize("MCP /mcp", bench_mcp(base, token, ns.goal, ns.timeout)))
    if ns.only in (None, "rest"):
        summaries.append(summarize("REST /api/v1", bench_rest(base, token, ns.goal, ns.timeout)))

    lines = ["# WP-00 Benchmark: MCP vs REST", "",
             f"- Phone: `{base}` · goal: `{ns.goal}` · n={n_runs}/transport",
             f"- Thời điểm: {time.strftime('%Y-%m-%d %H:%M:%S')}", ""]
    lines += ["| transport | create p50 | create p95 | total p50 | total p95 | statuses |",
              "|---|---|---|---|---|---|"]
    for s in summaries:
        lines.append(f"| {s['transport']} | {s['create_p50']} ms | {s['create_p95']} ms "
                     f"| {s['total_p50']} ms | {s['total_p95']} ms | {', '.join(s['statuses'])} |")
    lines += ["", "## Chi tiết từng lượt", ""]
    for s in summaries:
        lines.append(f"### {s['transport']}")
        lines += ["", "| # | create_ms | total_ms | status | task_id |",
                  "|---|---|---|---|---|"]
        for r in s["rows"]:
            lines.append(f"| {r['run']} | {r['create_ms']} | {r['total_ms']} "
                         f"| {r['status']} | `{r['task_id']}` |")
        lines.append("")

    # Kết luận gợi ý: ưu tiên total_p50; nếu chênh <15% → chọn theo độ dễ tích hợp
    if len(summaries) == 2:
        a, b = summaries
        diff = abs(a["total_p50"] - b["total_p50"]) / max(a["total_p50"], 1) * 100
        winner = a if a["total_p50"] <= b["total_p50"] else b
        lines += ["## Kết luận", "",
                  f"- Chênh lệch total p50 giữa hai transport: **{diff:.0f}%** "
                  f"({'không đáng kể' if diff < 15 else 'có ý nghĩa'}), "
                  f"nhanh hơn: **{winner['transport']}**.",
                  "- Gợi ý (kết hợp số liệu + độ dễ tích hợp Python): xem §G1 trong "
                  "`.agent/report.md`.", ""]
    out = HERE / "REPORT.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n→ ghi {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
