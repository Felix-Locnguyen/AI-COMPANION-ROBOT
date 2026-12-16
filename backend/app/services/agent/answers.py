"""WP-11 — AnswerSources: quyết định nguồn cho câu trả lời cuối.

Port pattern từ Mika `core/safety/verify/AnswerSources.kt`:
- Nguồn = bằng chứng THẬT đã ghi trong lượt (không gắn nguồn giả).
- Dedupe theo URL, giữ thứ tự xuất hiện, cap 5 (giới hạn UI hiện tại).
"""
from app.schemas.chat import SourceOut
from app.services.agent.evidence import Evidence

MAX_SOURCES = 5


def build_sources(evidence: list[Evidence]) -> list[SourceOut]:
    """Evidence → SourceOut cho ChatResponse.sources. Rỗng nếu không có."""
    seen: set[str] = set()
    out: list[SourceOut] = []
    for ev in evidence:
        if ev.url in seen:
            continue
        seen.add(ev.url)
        out.append(SourceOut(
            title=ev.title, url=ev.url, tool=ev.tool, run_id=ev.run_id,
            trust="untrusted",                # WP-04: web luôn untrusted
        ))
        if len(out) >= MAX_SOURCES:
            break
    return out
