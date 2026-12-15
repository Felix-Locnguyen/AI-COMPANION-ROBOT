from app.core.config import get_settings
from app.services.providers.base import AIProvider, ProviderError

# Endpoint OpenAI-compatible (verify 12/2026): base_url + nhãn lỗi
OPENAI_COMPATIBLE = {
    "deepseek": ("https://api.deepseek.com", "DeepSeek"),
    "groq": ("https://api.groq.com/openai/v1", "Groq"),
    "xai": ("https://api.x.ai/v1", "Grok"),
    "mimo": ("https://api.xiaomimimo.com/v1", "MiMo"),
}


def is_configured(name: str, api_key: str | None = None) -> bool:
    """Provider đủ cấu hình chưa? api_key resolve từ DB trước (None → .env fallback)."""
    settings = get_settings()
    if name == "ollama":
        return bool(settings.ollama_base_url)     # không cần key
    if name == "gemini":
        return bool(api_key or settings.gemini_api_key)
    if name == "openai":
        return bool(api_key or settings.openai_api_key)
    if name == "anthropic" or name in OPENAI_COMPATIBLE:
        return bool(api_key)                      # 6 hãng này chỉ nhận key từ DB
    return False


# Cache client theo (tên, key) — provider stateless ngoài HTTP client; tránh
# dựng lại TCP/TLS mỗi lượt chat (#7). Key thiếu → lỗi TRƯỚC khi cache.
_provider_cache: dict[tuple[str, str | None], "AIProvider"] = {}


def get_provider(name: str, api_key: str | None = None) -> AIProvider:
    """Trỏ provider theo tên. api_key do chat_service resolve từ DB (.env fallback);
    thiếu key → ProviderError (chat_service chuyển sang fallback)."""
    cache_key = (name, api_key)
    hit = _provider_cache.get(cache_key)
    if hit is not None:
        return hit
    provider = _build_provider(name, api_key)
    _provider_cache[cache_key] = provider
    return provider


def _build_provider(name: str, api_key: str | None = None) -> AIProvider:
    settings = get_settings()

    if name == "ollama":                          # không cần key — dùng OLLAMA_BASE_URL
        from app.services.providers.ollama import OllamaProvider
        return OllamaProvider(base_url=settings.ollama_base_url,
                              timeout_seconds=settings.ai_timeout_seconds)

    if name in OPENAI_COMPATIBLE:
        base_url, label = OPENAI_COMPATIBLE[name]
        _require_key(label, api_key)
        from app.services.providers.openai import OpenAIProvider
        return OpenAIProvider(api_key=api_key, base_url=base_url, label=label,
                              timeout_seconds=settings.ai_timeout_seconds)

    if name == "anthropic":
        _require_key("Claude (Anthropic)", api_key)
        from app.services.providers.claude import ClaudeProvider     # Pha 8
        return ClaudeProvider(api_key=api_key,
                              timeout_seconds=settings.ai_timeout_seconds)

    if name == "gemini":
        key = api_key or settings.gemini_api_key
        if not key:
            raise ProviderError("Thiếu API key Gemini (thêm trong Settings → API Key)")
        from app.services.providers.gemini import GeminiProvider
        return GeminiProvider(api_key=key, timeout_seconds=settings.ai_timeout_seconds)

    if name == "openai":
        key = api_key or settings.openai_api_key
        if not key:
            raise ProviderError("Thiếu API key ChatGPT (OpenAI)")
        from app.services.providers.openai import OpenAIProvider   # Pha 6
        return OpenAIProvider(api_key=key, timeout_seconds=settings.ai_timeout_seconds)

    raise ProviderError(f"Provider không xác định: {name}")


def _require_key(label: str, api_key: str | None) -> None:
    if not api_key:
        raise ProviderError(f"Thiếu API key cho {label} — thêm trong Settings → API Key")
