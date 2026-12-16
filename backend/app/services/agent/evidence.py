"""WP-11 — EvidenceLedger: thu thập BẰNG CHỨNG từ mọi tool trong lượt.

Port pattern từ Mika `core/safety/verify/EvidenceLedger.kt` (rút gọn):
không chỉ web_search mà cả fetch_page — mỗi成功 call → Evidence(run_id chung).
Không có bảng riêng (in-memory/turn) — nguồn cuối do AnswerSources quyết định.
"""
import json
from dataclasses import dataclass

from app.services.tools import ToolCallLog


@dataclass
class Evidence:
    tool: str          # web_search | fetch_page
    url: str
    title: str
    snippet: str = ""
    run_id: str | None = None


def collect_evidence(calls: list[ToolCallLog], run_id: str) -> list[Evidence]:
    """Đọc kết quả THÀNH CÔNG của mọi tool trong 1 lượt → danh sách Evidence.

    - web_search → mỗi result 1 Evidence (title/url/snippet)
    - fetch_page → 1 Evidence (title=url, snippet=head của content)
    - call lỗi / JSON hỏng → bỏ qua (không bịa nguồn)
    """
    evidence: list[Evidence] = []
    for call in calls:
        if not call.ok:
            continue
        try:
            data = json.loads(call.result or "{}")
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict) or not data.get("ok"):
            continue
        if call.name == "web_search":
            for item in data.get("results") or []:
                url = item.get("url") or ""
                title = (item.get("title") or "").strip()
                if url and title:
                    evidence.append(Evidence(
                        tool="web_search", url=url, title=title,
                        snippet=(item.get("snippet") or "")[:300],
                        run_id=run_id,
                    ))
        elif call.name == "fetch_page":
            url = data.get("url") or ""
            if url:
                evidence.append(Evidence(
                    tool="fetch_page", url=url, title=url,
                    snippet=(data.get("content") or "")[:200],
                    run_id=run_id,
                ))
    return evidence
