"""Jina — POST https://s.jina.ai/ {"q","num"} Bearer.
Contract sao từ Mika core/search/JinaSearch.kt."""
import httpx

from app.core.config import get_settings
from app.services.search.base import SearchError, SearchHit

URL = "https://s.jina.ai/"


class JinaSearch:
    name = "jina"

    async def search(self, query: str, max_results: int) -> list[SearchHit]:
        settings = get_settings()
        key = (settings.search_api_key or "").strip()
        if not key:
            raise SearchError("thiếu SEARCH_API_KEY cho jina")
        try:
            async with httpx.AsyncClient(timeout=settings.web_search_timeout) as client:
                res = await client.post(
                    URL, json={"q": query, "num": max_results},
                    headers={"Authorization": f"Bearer {key}"},
                )
                res.raise_for_status()
                data = res.json()
        except Exception as e:
            raise SearchError(f"jina: {e}") from e

        rows = data.get("data")
        if not isinstance(rows, list):
            raise SearchError("jina: phản hồi không có data array")
        hits: list[SearchHit] = []
        for item in rows[:max_results]:
            if not isinstance(item, dict):
                continue
            url = item.get("url") or ""
            title = (item.get("title") or "").strip()
            if not url or not title:
                continue
            snippet = (item.get("description") or item.get("content") or "").strip()
            hits.append(SearchHit(title=title, url=url, snippet=snippet[:300]))
        return hits
