"""CircuitBreaker theo provider NAME (WP-03) — port pattern từ Mika
`core/model/CircuitBreaker.kt` (Closed/Open/HalfOpen).

- Chỉ ĐẾM lỗi server (5xx/timeout/mất kết nối) — 429 là việc của KeyPool,
  400/401 là config/key → không mở circuit (AC: 3 lỗi 5xx → Open, bỏ qua
  provider trong reset_timeout).
- Đặt theo `name` và ở tầng trên factory cache (ghi chú WP-03 trong plan).
"""
import logging
import time

logger = logging.getLogger("app.providers")

CLOSED, OPEN, HALF_OPEN = "closed", "open", "half_open"


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, reset_timeout_s: float = 30.0,
                 now=None):
        self.failure_threshold = failure_threshold
        self.reset_timeout_s = reset_timeout_s
        self._now = now or time.monotonic
        # name → {"state", "opened_at", "failures", "probe_at"}
        self._state: dict[str, dict] = {}

    def _entry(self, name: str) -> dict:
        if name not in self._state:
            self._state[name] = {"state": CLOSED, "opened_at": None,
                                 "failures": 0, "probe_at": None}
        return self._state[name]

    def allow(self, name: str) -> bool:
        """True nếu request được phép đi vào provider này."""
        e = self._entry(name)
        if e["state"] == CLOSED:
            return True
        now = self._now()
        if e["state"] == OPEN:
            if now - (e["opened_at"] or 0) >= self.reset_timeout_s:
                e["state"] = HALF_OPEN           # hết hạn → cho 1 probe
                e["probe_at"] = now
                logger.info("circuit %s → half-open (probe)", name)
                return True
            return False
        # HALF_OPEN: đã cho 1 probe — nếu probe treo quá reset_timeout → cho probe lại
        if now - (e["probe_at"] or 0) >= self.reset_timeout_s:
            e["probe_at"] = now
            return True
        return False

    def record_success(self, name: str) -> None:
        e = self._entry(name)
        if e["state"] != CLOSED:
            logger.info("circuit %s → closed (hồi phục)", name)
        e.update(state=CLOSED, opened_at=None, failures=0, probe_at=None)

    def record_failure(self, name: str) -> None:
        e = self._entry(name)
        if e["state"] == HALF_OPEN:
            e.update(state=OPEN, opened_at=self._now(), failures=0, probe_at=None)
            logger.warning("circuit %s → open (probe lỗi)", name)
            return
        e["failures"] += 1
        if e["failures"] >= self.failure_threshold:
            e.update(state=OPEN, opened_at=self._now(), failures=0, probe_at=None)
            logger.warning("circuit %s → open (%d lỗi server liên tiếp)",
                           name, self.failure_threshold)

    def state_of(self, name: str) -> str:
        return self._entry(name)["state"]


_breaker: CircuitBreaker | None = None


def get_breaker() -> CircuitBreaker:
    """Singleton theo Settings (cb_failure_threshold / cb_reset_timeout_ms)."""
    global _breaker
    if _breaker is None:
        from app.core.config import get_settings
        s = get_settings()
        _breaker = CircuitBreaker(
            failure_threshold=s.cb_failure_threshold,
            reset_timeout_s=s.cb_reset_timeout_ms / 1000.0,
        )
    return _breaker
