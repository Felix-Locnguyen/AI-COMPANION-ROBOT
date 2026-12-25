"""Port từ `backend/app/services/mika/client.py` (GĐ3 T3.2).

Contract Mika REST (verify trên phone v0.1.61):
  POST /api/v1/tasks {goal}              → 201 {task_id, status, ...}
  GET  /api/v1/tasks/{id}                → {task_id, status, ...}
  POST /api/v1/tasks/{id}/wait {timeout_s} → long-poll đến trạng thái
Auth: Authorization: Bearer <McpSettings token>.
"""
import asyncio
import os
import time

import httpx

TERMINAL_STATUSES = {"done", "failed", "cancelled"}


class MikaError(Exception):
    """Lỗi giao tiếp với điện thoại — message trả thẳng cho model."""


class MikaClient:
    def __init__(self, base_url: str, token: str, timeout: float = 30.0):
        self._base = base_url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        self._timeout = timeout

    async def _req(self, method: str, path: str, json_body: dict | None = None,
                   timeout: float | None = None) -> dict:
        try:
            async with httpx.AsyncClient(
                timeout=timeout or self._timeout, headers=self._headers
            ) as client:
                res = await client.request(method, f"{self._base}{path}",
                                           json=json_body)
                res.raise_for_status()
                return res.json() if res.content else {}
        except httpx.HTTPStatusError as e:
            raise MikaError(
                f"Mika HTTP {e.response.status_code}: {e.response.text[:200]}"
            ) from e
        except Exception as e:
            raise MikaError(f"Không kết nối được Mika ({self._base}): {e}") from e

    async def run_task(self, goal: str) -> dict:
        data = await self._req("POST", "/api/v1/tasks", {"goal": goal})
        if not (data.get("task_id") or data.get("id")):
            raise MikaError(f"Phản hồi tạo task thiếu id: {data}")
        return data

    async def task(self, task_id: str) -> dict:
        return await self._req("GET", f"/api/v1/tasks/{task_id}")

    async def wait(self, task_id: str, timeout_s: int = 10) -> dict:
        """Long-poll /wait — dict có 'status' (terminal: done/failed/cancelled)."""
        return await self._req(
            "POST", f"/api/v1/tasks/{task_id}/wait",
            {"timeout_s": timeout_s}, timeout=float(timeout_s) + 10,
        )

    async def conversation(self, conv_id: str) -> dict:
        """Đầu ra hội thoại Mika: {turns: [{user_text, outcome, ...}]}."""
        return await self._req("GET", f"/api/v1/conversations/{conv_id}")

    async def wait_until_done(self, task_id: str, deadline_s: float,
                              poll_s: float) -> dict:
        """Poll đến khi terminal hoặc quá deadline → MikaError nếu hết giờ."""
        deadline = time.monotonic() + deadline_s
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                data = await self.wait(task_id, timeout_s=max(1, min(10, int(remaining))))
            except MikaError:
                data = await self.task(task_id)  # /wait lỗi → GET trực tiếp
            status = str(data.get("status") or "")
            if status in TERMINAL_STATUSES:
                return data
            await asyncio.sleep(poll_s)
        raise MikaError(f"Task {task_id} chưa xong sau {deadline_s:g}s")


def get_client() -> MikaClient | None:
    """None khi thiếu MIKA_BASE_URL/MIKA_TOKEN (tool báo lỗi rõ cho model)."""
    base = os.getenv("MIKA_BASE_URL", "").strip()
    token = os.getenv("MIKA_TOKEN", "").strip()
    if not base or not token:
        return None
    return MikaClient(base, token)


def wait_deadline_s() -> float:
    # GĐ8 P2: Mika chạy thao tác thật trên phone (đo được ~56s) — user chấp nhận chờ
    return float(os.getenv("MIKA_WAIT_S", "120"))


def poll_seconds() -> float:
    return float(os.getenv("MIKA_POLL_S", "2"))
