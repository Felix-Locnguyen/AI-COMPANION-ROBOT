"""GĐ4 T4.1 — rules extractor (port từ backend/app/services/memory/extractor.py).

Chỉ trích từ TIN NGƯỜI DÙNG (không trích từ reply của model). Kill-switch:
`MEMORY_EXTRACTOR=off` — thay cho pydantic settings của Curb (mcp_server chỉ đọc env).
"""
import os
import re

# (kind, pattern) — "tôi thích trả lời ngắn" → preference
_RULES: list[tuple[str, re.Pattern]] = [
    ("preference", re.compile(
        r"(?:tôi|mình|tao|tớ)\s+(?:thích|yêu thích)\s+(.{3,120}?)(?:[.!?;\n]|$)",
        re.IGNORECASE,
    )),
    ("preference", re.compile(
        r"(?:tôi|mình)\s+(?:không thích|ghét)\s+(.{3,120}?)(?:[.!?;\n]|$)",
        re.IGNORECASE,
    )),
    ("fact", re.compile(
        r"(?:tôi|mình)\s+(?:là|tên là|sống ở|ở)\s+(.{3,120}?)(?:[.!?;\n]|$)",
        re.IGNORECASE,
    )),
]


def extract_memories(user_text: str) -> list[dict]:
    """Trích memory từ tin người dùng → [{"kind", "content"}] (có thể rỗng)."""
    if os.getenv("MEMORY_EXTRACTOR", "rules") == "off":
        return []
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for kind, pattern in _RULES:
        for m in pattern.finditer(user_text or ""):
            content = re.sub(r"\s+", " ", m.group(1)).strip(" ,;:")
            if len(content) < 3:
                continue
            key = (kind, content.lower())
            if key in seen:
                continue
            seen.add(key)
            out.append({"kind": kind, "content": content})
    return out
