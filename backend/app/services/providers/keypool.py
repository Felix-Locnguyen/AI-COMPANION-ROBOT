"""KeyPool (WP-03) — xoay nhiều key, cooldown khi 429, bỏ key hỏng 401/403.

Port pattern từ Mika `core/model/KeyPoolManager.kt`:
- 429 → key nghỉ (key_cooldown_seconds) rồi quay lại sau (AC: xoay sang
  key B ngay, key A nghỉ — <100ms vì mọi thứ nằm in-memory).
- 401/403 → key chết vĩnh viễn (không xoay vòng cho đến khi restart).
- Thành công → reset trạng thái key.

Key đến từ: key đã resolve (DB/.env) + danh sách phụ `*_API_KEYS` (phẩy, config).
"""
import logging
import time
from dataclasses import dataclass

logger = logging.getLogger("app.providers")


@dataclass
class _KeyState:
    key: str
    dead: bool = False
    cooldown_until: float = 0.0
    last_used: float = 0.0


class KeyPool:
    def __init__(self, cooldown_s: float = 60.0, now=None):
        self.cooldown_s = cooldown_s
        self._now = now or time.monotonic
        # name → list[_KeyState] (đã đăng ký)
        self._pools: dict[str, list[_KeyState]] = {}

    def register(self, name: str, keys: list[str | None]) -> None:
        """Đăng ký/ghép key cho provider (idempotent, giữ thứ tự)."""
        pool = self._pools.setdefault(name, [])
        have = {s.key for s in pool}
        for k in keys:
            if k and k not in have:
                pool.append(_KeyState(key=k))
                have.add(k)

    def keys_for(self, name: str, primary: str | None) -> list[str]:
        """Thứ tự thử: key của conversation (primary) trước, rồi key phụ."""
        self.register(name, [primary])
        pool = [s.key for s in self._pools.get(name, [])]
        if primary and primary in pool:
            return [primary] + [k for k in pool if k != primary]
        return pool

    def next_usable(self, name: str) -> str | None:
        """Key đang dùng được (không chết, hết cooldown) — round-robin least-used."""
        now = self._now()
        usable = [s for s in self._pools.get(name, [])
                  if not s.dead and s.cooldown_until <= now]
        if not usable:
            return None
        usable.sort(key=lambda s: s.last_used)
        chosen = usable[0]
        chosen.last_used = now
        return chosen.key

    def is_usable(self, name: str, key: str | None) -> bool:
        """Key có đang dùng được không (chưa đăng ký → coi như dùng được)."""
        state = self._find(name, key) if key is not None else None
        if state is None:
            return True
        return not state.dead and state.cooldown_until <= self._now()

    def report(self, name: str, key: str, kind: str) -> None:
        """Báo kết quả cho key: rate_limit → cooldown · auth → chết · khác → bỏ qua."""
        state = self._find(name, key)
        if state is None:
            return
        if kind == "rate_limit":
            state.cooldown_until = self._now() + self.cooldown_s
            logger.info("key %s…(%s) cooldown %.0fs (429)",
                        key[:6], name, self.cooldown_s)
        elif kind == "auth":
            state.dead = True
            logger.warning("key %s…(%s) bị loại vĩnh viễn (401/403)", key[:6], name)

    def report_success(self, name: str, key: str) -> None:
        state = self._find(name, key)
        if state is not None:
            state.cooldown_until = 0.0      # healthy — bỏ cooldown

    def _find(self, name: str, key: str) -> _KeyState | None:
        for s in self._pools.get(name, []):
            if s.key == key:
                return s
        return None


_pool: KeyPool | None = None


def get_key_pool() -> KeyPool:
    global _pool
    if _pool is None:
        from app.core.config import get_settings
        _pool = KeyPool(cooldown_s=get_settings().key_cooldown_seconds)
    return _pool
