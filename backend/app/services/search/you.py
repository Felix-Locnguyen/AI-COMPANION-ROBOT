"""You.com — không key: GET free 100/ngày; có key: POST ydc-index.
Contract sao từ Mika core/search/YouSearch.kt."""
import httpx

from app.core.config import get_settings
from app.services.search.base import SearchError, SearchHit

KEYLESS_URL = "https://api.you.com/v1/agents/search"
KEYED_URL = "https://ydc-index.io/v1/search"


class YouSearch:
    name = "you"

    async def search(self, query: str, max_results: int) -> list[SearchHit]:
        settings = get_settings()
        key = (settings.search_api_key or "").strip()
        try:
            async with httpx.AsyncClient(timeout=settings.web_search_timeout) as client:
                if key:
                    res = await client.post(
                        KEYED_URL,
                        json={"query": query, "count": max_results},
                        headers={"X-API-Key": key},
                    )
                else:
                    res = await client.get(
                        KEYLESS_URL,
                        params={"query": query, "count": str(max_results)},
                    )
                res.raise_for_status()
                data = res.json()
        except Exception as e:
            raise SearchError(f"you.com: {e}") from e

        results = data.get("results")
        if not isinstance(results, dict):
            raise SearchError("you.com: phản hồi không có results object")
        web = results.get("web")
        if not web:                          # results:{} = không có kết quả (200, không phải lỗi)
            return []
        hits: list[SearchHit] = []
        for item in web[:max_results]:
            url = item.get("url") or ""
            title = (item.get("title") or "").strip()
            if not url or not title:
                continue
            snippets = item.get("snippets") or []
            snippet = (item.get("description") or "").strip() or (
                snippets[0] if snippets else ""
            )
            hits.append(SearchHit(title=title, url=url, snippet=snippet[:300]))
        return hits
