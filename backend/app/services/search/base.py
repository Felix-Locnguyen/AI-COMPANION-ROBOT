"""WP-04 — hợp đồng chung cho search provider."""
from dataclasses import dataclass
from typing import Protocol


@dataclass
class SearchHit:
    title: str
    url: str
    snippet: str = ""
    trust: str = "untrusted"      # AC: mọi web đều untrusted (Mika: Trust.Untrusted)


class SearchError(Exception):
    """Lỗi provider — message trả về cho model (không nuốt, không im lặng)."""


class SearchProvider(Protocol):
    name: str

    async def search(self, query: str, max_results: int) -> list[SearchHit]: ...
