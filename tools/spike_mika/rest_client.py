#!/usr/bin/env python3
"""Spike client REST cho Mika (WP-00) — chỉ dùng cho spike, KHÔNG vào production.

Kết nối như mcp_client.py (env hoặc .agent/mika-connection.env).

Dùng:
  python rest_client.py info                      # GET /api/v1 (discovery)
  python rest_client.py run "mở Cài đặt, đọc phiên bản Android"
  python rest_client.py status <task_id>
  python rest_client.py wait <task_id> [--timeout 30]
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

ENV_FILE = Path(__file__).resolve().parents[2] / ".agent" / "mika-connection.env"

# RemoteTasks.kt: done | failed | cancelled
TERMINAL = {"done", "failed", "cancelled"}


def load_conn() -> tuple[str, str]:
    base = os.environ.get("MIKA_BASE_URL", "").rstrip("/")
    token = os.environ.get("MIKA_TOKEN", "").strip()
    if not base and ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line.startswith("MIKA_BASE_URL="):
                base = line.split("=", 1)[1].strip().rstrip("/")
            elif line.startswith("MIKA_TOKEN="):
                token = line.split("=", 1)[1].strip()
    if not base or not token:
        sys.exit(f"Thiếu MIKA_BASE_URL / MIKA_TOKEN (env hoặc {ENV_FILE})")
    return base, token


def client(base: str, token: str) -> httpx.Client:
    return httpx.Client(
        base_url=base,
        timeout=35.0,
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"},
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["info", "run", "status", "wait"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--timeout", type=int, default=30)
    ns = ap.parse_args()

    base, token = load_conn()
    c = client(base, token)
    print(f"# {base}/api/v1", file=sys.stderr)

    if ns.cmd == "info":
        r = c.get("/api/v1")
        r.raise_for_status()
        print(json.dumps(r.json(), ensure_ascii=False, indent=2))
    elif ns.cmd == "run":
        if not ns.arg:
            sys.exit("cần goal")
        t0 = time.monotonic()
        r = c.post("/api/v1/tasks", json={"goal": ns.arg})
        dt = (time.monotonic() - t0) * 1000
        r.raise_for_status()
        task = r.json()
        print(json.dumps({"create_ms": round(dt), **task}, ensure_ascii=False))
    elif ns.cmd == "status":
        r = c.get(f"/api/v1/tasks/{ns.arg}")
        r.raise_for_status()
        print(json.dumps(r.json(), ensure_ascii=False))
    elif ns.cmd == "wait":
        # long-poll /wait lặp đến khi terminal (RemoteTaskApi: /wait timeout_s)
        deadline = time.monotonic() + ns.timeout
        while time.monotonic() < deadline:
            r = c.post(f"/api/v1/tasks/{ns.arg}/wait",
                       json={"timeout_s": min(15, ns.timeout)})
            r.raise_for_status()
            data = r.json()
            if data.get("status") in TERMINAL:
                print(json.dumps(data, ensure_ascii=False))
                return
        sys.exit(f"chưa xong sau {ns.timeout}s — kiểm tra status thủ công")


if __name__ == "__main__":
    main()
