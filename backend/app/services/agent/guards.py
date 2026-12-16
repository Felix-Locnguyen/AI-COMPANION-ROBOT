"""Guard chống lặp/kẹt tool (WP-01) — cùng (tool, args) lặp quá N lần trong
một lượt chat → chặn, trả lỗi cho model tự dừng (không crash chat)."""
import hashlib
import json


class LoopGuard:
    def __init__(self, max_repeats: int = 3):
        self.max_repeats = max_repeats
        self._seen: dict[str, int] = {}

    def _key(self, name: str, arguments: dict) -> str:
        raw = json.dumps(arguments, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(f"{name}\x00{raw}".encode()).hexdigest()

    def before(self, name: str, arguments: dict) -> str | None:
        """Trả về lý do chặn (str) nếu bị guard; None → cho qua."""
        key = self._key(name, arguments)
        self._seen[key] = self._seen.get(key, 0) + 1
        if self._seen[key] > self.max_repeats:
            return "loop_guard"
        return None

    def reset(self) -> None:
        self._seen.clear()
