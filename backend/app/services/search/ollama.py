"""Ollama web search — POST https://ollama.com/api/web_search
{"query","max_results"} Bearer (API key Ollama.com, không phải local).
Contract sao từ Mika core/search/OllamaSearch.kt."""
import httpx

from app.core.config import get_settings
from app.services.search.base import SearchError, SearchHit

URL = "https://ollama.com/api/web_search"


class OllamaSearch:
    name = "ollama"

    async def search(self, query: str, max_results: int) -> list[SearchHit]:
        settings = get_settings()
        key = (settings.search_api_key or "").strip()
        if not key:
            raise SearchError("thiếu SEARCH_API_KEY cho ollama.com web search")
        try:
            async with httpx.AsyncClient(timeout=settings.web_search_timeout) as client:
                res = await client.post(
                    URL,
                    json={"query": query, "max_results": min(max_results, 10)},
                    headers={"Authorization": f"Bearer {key}"},
                )
                res.raise_for_status()
                data = res.json()
        except Exception as e:
            raise SearchError(f"ollama: {e}") from e

        rows = data.get("results")
        if not isinstance(rows, list):
            raise SearchError("ollama: phản hồi không có results array")
        hits: list[SearchHit] = []
        for item in rows[:max_results]:
            if not isinstance(item, dict):
                continue
            url = item.get("url") or ""
            title = (item.get("title") or "").strip()
            if not url or not title:
                continue
            snippet = (item.get("content") or "").strip()
            hits.append(SearchHit(title=title, url=url, snippet=snippet[:300]))
        return hits
