from app.core.config import get_settings
from app.services.providers.base import AIProvider, ProviderError


def is_configured(name: str) -> bool:
    """Provider này có đủ cấu hình (key/base_url) để dùng không?"""
    settings = get_settings()
    if name == "gemini":
        return bool(settings.gemini_api_key)
    if name == "openai":
        return bool(settings.openai_api_key)
    if name == "ollama":
        return bool(settings.ollama_base_url)
    return False


def get_provider(name: str) -> AIProvider:
    settings = get_settings()

    if name == "gemini":
        if not settings.gemini_api_key:
            raise ProviderError("Thiếu GEMINI_API_KEY trong môi trường")
        from app.services.providers.gemini import GeminiProvider
        return GeminiProvider(api_key=settings.gemini_api_key,
                              timeout_seconds=settings.ai_timeout_seconds)

    if name == "openai":
        if not settings.openai_api_key:
            raise ProviderError("Thiếu OPENAI_API_KEY trong môi trường")
        from app.services.providers.openai import OpenAIProvider   # Pha 6
        return OpenAIProvider(api_key=settings.openai_api_key,
                              timeout_seconds=settings.ai_timeout_seconds)

    if name == "ollama":
        from app.services.providers.ollama import OllamaProvider   # Pha 6
        return OllamaProvider(base_url=settings.ollama_base_url,
                              timeout_seconds=settings.ai_timeout_seconds)

    raise ProviderError(f"Provider không xác định: {name}")