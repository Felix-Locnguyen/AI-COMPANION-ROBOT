"""WP-07 — client REST Mika (G1: transport REST `/api/v1`).

Contract đã verify trực tiếp trên phone v0.1.61 (xem .agent/report.md):
  GET  /api/v1                 → discovery (capabilities)
  POST /api/v1/tasks {goal}    → 201 {task_id, status, ...}
  GET  /api/v1/tasks/{id}      → {task_id, status, ...}
  POST /api/v1/tasks/{id}/wait {timeout_s} → long-poll đến trạng thái
Auth: Authorization: Bearer <McpSettings token>.
"""
import asyncio
import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger("app.mika")

TERMINAL_STATUSES = {"done", "failed", "cancelled"}


class MikaError(Exception):
    """Lỗi giao tiếp với điện thoại — message trả thẳng cho model/job."""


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

    async def info(self) -> dict:
        return await self._req("GET", "/api/v1")

    async def device_state(self) -> dict:
        """Đọc trạng thái màn hình và khóa trên điện thoại."""
        return await self._req("GET", "/api/v1/device")

    async def wake_device(self) -> dict:
        """Gửi yêu cầu bật màn hình; chỉ hoạt động khi Mika bật quyền remote wake."""
        return await self._req("POST", "/api/v1/device/wake", {})

    async def run_task(self, goal: str) -> dict:
        data = await self._req("POST", "/api/v1/tasks", {"goal": goal})
        if not (data.get("task_id") or data.get("id")):
            raise MikaError(f"Phản hồi tạo task thiếu id: {data}")
        return data

    async def task(self, task_id: str) -> dict:
        return await self._req("GET", f"/api/v1/tasks/{task_id}")

    async def wait(self, task_id: str, timeout_s: int = 10) -> dict:
        """Long-poll /wait — trả về dict có 'status' (terminal: done/failed/cancelled)."""
        return await self._req(
            "POST", f"/api/v1/tasks/{task_id}/wait",
            {"timeout_s": timeout_s}, timeout=float(timeout_s) + 10,
        )

    async def wait_until_done(self, task_id: str, deadline_s: float,
                              poll_s: float) -> dict:
        """Poll/wait đến khi terminal hoặc quá deadline → ném MikaError nếu hết giờ."""
        waited = 0.0
        while waited < deadline_s:
            try:
                data = await self.wait(task_id, timeout_s=min(10, int(deadline_s - waited)))
            except MikaError:
                data = await self.task(task_id)          # /wait lỗi → GET trực tiếp
            status = str(data.get("status") or "")
            if status in TERMINAL_STATUSES:
                return data
            waited += poll_s + 1
            await asyncio.sleep(poll_s)
        raise MikaError(f"Task {task_id} chưa xong sau {deadline_s:g}s")


def get_client(timeout: float | None = None) -> MikaClient | None:
    """None khi thiếu cấu hình (tool/API tự ẩn hoặc báo lỗi rõ).
    `timeout` cho probe startup (ngắn, không giữ app chờ phone30s)."""
    s = get_settings()
    if not s.mika_enabled or not s.mika_base_url or not s.mika_token:
        return None
    return MikaClient(s.mika_base_url, s.mika_token,
                      timeout=timeout or 30.0)
