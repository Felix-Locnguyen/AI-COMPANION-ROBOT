"""Exa — POST https://api.exa.ai/search {"query","numResults","contents"} Bearer.
Contract sao từ Mika core/search/ExaSearch.kt."""
import httpx

from app.core.config import get_settings
from app.services.search.base import SearchError, SearchHit

URL = "https://api.exa.ai/search"


class ExaSearch:
    name = "exa"

    async def search(self, query: str, max_results: int) -> list[SearchHit]:
        settings = get_settings()
        key = (settings.search_api_key or "").strip()
        if not key:
            raise SearchError("thiếu SEARCH_API_KEY cho exa")
        try:
            async with httpx.AsyncClient(timeout=settings.web_search_timeout) as client:
                res = await client.post(
                    URL,
                    json={"query": query, "numResults": max_results,
                          "contents": {"highlights": True}},
                    headers={"Authorization": f"Bearer {key}"},
                )
                res.raise_for_status()
                data = res.json()
        except Exception as e:
            raise SearchError(f"exa: {e}") from e

        rows = data.get("results")
        if not isinstance(rows, list):
            raise SearchError("exa: phản hồi không có results array")
        hits: list[SearchHit] = []
        for item in rows[:max_results]:
            if not isinstance(item, dict):
                continue
            url = item.get("url") or ""
            title = (item.get("title") or "").strip()
            if not url or not title:
                continue
            highlights = [h.strip() for h in (item.get("highlights") or []) if h.strip()]
            snippet = " … ".join(highlights) or (
                item.get("summary") or item.get("text") or ""
            )
            hits.append(SearchHit(title=title, url=url, snippet=str(snippet)[:300]))
        return hits
