#!/usr/bin/env python3
"""Spike client MCP cho Mika (WP-00) — chỉ dùng cho spike, KHÔNG vào production.

Kết nối: env MIKA_BASE_URL + MIKA_TOKEN, hoặc file .agent/mika-connection.env
  MIKA_BASE_URL=http://<phone-ip>:8765
  MIKA_TOKEN=<access token>

Dùng:
  python mcp_client.py tools                      # liệt kê tool
  python mcp_client.py call mika_run_task '{"goal":"mở Cài đặt, đọc phiên bản Android"}'
  python mcp_client.py call mika_task_status '{"task_id":"<id>"}'
"""
import argparse
import json
import os
import sys
from pathlib import Path

import httpx

ENV_FILE = Path(__file__).resolve().parents[2] / ".agent" / "mika-connection.env"


def load_conn() -> tuple[str, str]:
    base = os.environ.get("MIKA_BASE_URL", "").rstrip("/")
    token = os.environ.get("MIKA_TOKEN", "")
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


class MikaMcp:
    """JSON-RPC 2.0 qua POST /mcp (Streamable HTTP, không SSE — McpRpc.kt)."""

    def __init__(self, base: str, token: str):
        self._id = 0
        self._c = httpx.Client(
            base_url=base,
            timeout=30.0,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
        )

    def rpc(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        r = self._c.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": self._id, "method": method,
                  "params": params or {}},
        )
        r.raise_for_status()
        body = r.json()
        if "error" in body:
            raise RuntimeError(body["error"])
        return body["result"]

    def init(self) -> dict:
        # legacy initialize được hỗ trợ (McpRpc.kt:81-84) — không cần _meta
        return self.rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "clientInfo": {"name": "curb-spike", "version": "0"},
        })

    def tools(self) -> list[dict]:
        return self.rpc("tools/list")["tools"]

    def call(self, name: str, args: dict) -> dict:
        return self.rpc("tools/call", {"name": name, "arguments": args})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["tools", "call"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("args", nargs="?", default="{}")
    ns = ap.parse_args()

    base, token = load_conn()
    m = MikaMcp(base, token)
    print(f"# {base}/mcp", file=sys.stderr)

    if ns.cmd == "tools":
        tools = m.init() and m.tools()
        for t in tools:
            print(f"- {t['name']}: {t.get('description', '')[:90]}")
        print(f"total: {len(tools)}", file=sys.stderr)
    else:
        if not ns.name:
            sys.exit("cần tên tool")
        result = m.call(ns.name, json.loads(ns.args))
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
