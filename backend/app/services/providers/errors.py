"""Phân loại lỗi provider (WP-03) — dùng chung cho CircuitBreaker/KeyPool/waterfall.

Trả về: rate_limit (429) · auth (401/403) · server (5xx/timeout/mất kết nối)
        · config (400 lỗi cấu hình, model sai…)
"""
import re

from app.services.providers.base import ProviderError

_HTTP_CODE = re.compile(r"HTTP (\d{3})")


def classify_error(e: Exception) -> str:
    s = str(e)
    low = s.lower()
    if "429" in s or "rate limit" in low:
        return "rate_limit"
    if ("401" in s or "403" in s or "invalid api key" in low
            or "unauthorized" in low or "forbidden" in low):
        return "auth"
    if "timeout" in low or "lỗi kết nối" in s or "connection" in low:
        return "server"
    m = _HTTP_CODE.search(s)
    if m:
        code = int(m.group(1))
        if 500 <= code <= 599:
            return "server"
        if code in (401, 403):
            return "auth"
        if code == 429:
            return "rate_limit"
        return "config"
    if isinstance(e, ProviderError):
        return "config"
    return "server"          # lỗi không xác định → coi như server (không đốt key)
