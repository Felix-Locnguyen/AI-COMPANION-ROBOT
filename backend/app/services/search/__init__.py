"""WP-04 — Search provider (port pattern từ Mika core/search).

Chọn provider bằng SEARCH_PROVIDER (+ SEARCH_FALLBACKS) — lỗi provider →
thử provider kế tiếp theo thứ tự cấu hình; KHÔNG âm thầm đổi (báo rõ trong kết quả).
"""
from app.services.search.base import SearchError, SearchHit, SearchProvider
from app.services.search.deepseek import DeepSeekSearch
from app.services.search.exa import ExaSearch
from app.services.search.jina import JinaSearch
from app.services.search.ollama import OllamaSearch
from app.services.search.searxng import SearxngSearch
from app.services.search.you import YouSearch

_PROVIDERS: dict[str, type] = {
    "searxng": SearxngSearch,
    "you": YouSearch,
    "jina": JinaSearch,
    "exa": ExaSearch,
    "deepseek": DeepSeekSearch,
    "ollama": OllamaSearch,
}


def get_search_provider(name: str) -> SearchProvider:
    cls = _PROVIDERS.get(name)
    if cls is None:
        raise SearchError(
            f"search provider '{name}' không tồn tại — đang có: {', '.join(sorted(_PROVIDERS))}"
        )
    return cls()


def provider_names() -> list[str]:
    return sorted(_PROVIDERS)


__all__ = [
    "SearchError", "SearchHit", "SearchProvider",
    "get_search_provider", "provider_names",
]
