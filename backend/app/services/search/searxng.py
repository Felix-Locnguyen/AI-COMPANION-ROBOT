"""SearXNG (mặc định) — GET {base}/search?format=json. Đã có sẵn từ Phase 2."""
import httpx

from app.core.config import get_settings
from app.services.search.base import SearchError, SearchHit


def html_search_url(query: str) -> str:
    """URL HTML cho người dùng tự mở khi search lỗi (hint §2)."""
    from urllib.parse import quote
    base = get_settings().searxng_base_url.rstrip("/")
    return f"{base}/search?q={quote(query)}"


class SearxngSearch:
    name = "searxng"

    async def search(self, query: str, max_results: int) -> list[SearchHit]:
        from urllib.parse import quote
        settings = get_settings()
        api_url = (f"{settings.searxng_base_url.rstrip('/')}/search"
                   f"?q={quote(query)}&format=json")
        try:
            async with httpx.AsyncClient(
                timeout=settings.web_search_timeout, follow_redirects=True
            ) as client:
                res = await client.get(api_url, headers={"Accept": "application/json"})
                res.raise_for_status()
                data = res.json()
        except Exception as e:
            # giữ nguyên wording cũ (test_assert "SearXNG" in error)
            raise SearchError(f"Không kết nối được SearXNG: {e}") from e

        hits: list[SearchHit] = []
        for item in (data.get("results") or [])[:max_results]:
            url = item.get("url") or ""
            title = (item.get("title") or "").strip()
            if not url or not title:
                continue
            hits.append(SearchHit(
                title=title, url=url,
                snippet=((item.get("content") or "").strip())[:300],
            ))
        return hits
