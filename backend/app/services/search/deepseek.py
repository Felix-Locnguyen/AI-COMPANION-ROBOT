"""DeepSeek search — POST https://api.deepseek.com/v1/tools/search
{"query","count","need_content":false} Bearer (cùng key với chat DeepSeek).
Contract sao từ Mika core/search/DeepSeekSearch.kt."""
import httpx

from app.core.config import get_settings
from app.services.search.base import SearchError, SearchHit

URL = "https://api.deepseek.com/v1/tools/search"


class DeepSeekSearch:
    name = "deepseek"

    async def search(self, query: str, max_results: int) -> list[SearchHit]:
        settings = get_settings()
        key = (settings.search_api_key or "").strip()
        if not key:
            raise SearchError("thiếu SEARCH_API_KEY cho deepseek")
        try:
            async with httpx.AsyncClient(timeout=settings.web_search_timeout) as client:
                res = await client.post(
                    URL,
                    json={"query": query, "count": max_results, "need_content": False},
                    headers={"Authorization": f"Bearer {key}"},
                )
                res.raise_for_status()
                data = res.json()
        except Exception as e:
            raise SearchError(f"deepseek: {e}") from e

        rows = data.get("results")
        if not isinstance(rows, list):
            raise SearchError("deepseek: phản hồi không có results array")
        hits: list[SearchHit] = []
        for item in rows[:max_results]:
            if not isinstance(item, dict):
                continue
            url = item.get("url") or ""
            title = (item.get("title") or "").strip()
            if not url or not title:
                continue
            snippet = (item.get("snippet") or item.get("summary") or "").strip()
            hits.append(SearchHit(title=title, url=url, snippet=snippet[:300]))
        return hits
