from functools import lru_cache

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError
from app.integrations.llm.anthropic_client import AnthropicLLM
from app.integrations.llm.base import LLMClient
from app.integrations.llm.openai_compat import OpenAICompatibleLLM


@lru_cache
def get_llm_client() -> LLMClient:
    """Pick the provider from settings. Missing keys give a clear 503 instead of a crash at startup,
    so the rest of the app keeps working without any LLM account."""
    settings = get_settings()
    if settings.llm_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise ServiceUnavailableError("The AI assistant is not configured (missing ANTHROPIC_API_KEY).")
        return AnthropicLLM(settings.anthropic_api_key, settings.llm_model, settings.llm_max_tokens)

    if not settings.llm_api_key:
        raise ServiceUnavailableError("The AI assistant is not configured (missing LLM_API_KEY).")
    return OpenAICompatibleLLM(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        max_tokens=settings.llm_max_tokens,
        timeout=settings.llm_timeout_seconds,
    )
