from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import SystemConfig


def get_runtime_ai_settings(db: Optional[Session] = None) -> dict[str, Any]:
    """Combine non-secret runtime DB overrides with env var secret presence checks."""
    settings = get_settings()
    provider = settings.llm_provider
    model = settings.llm_model
    search_provider = settings.web_search_provider
    allow_dev = settings.allow_dev_extractive_mode

    if db is not None:
        cfg = db.execute(select(SystemConfig).where(SystemConfig.key == "ai_settings")).scalar_one_or_none()
        if cfg and isinstance(cfg.value_json, dict):
            provider = cfg.value_json.get("llm_provider", provider)
            model = cfg.value_json.get("llm_model", model)
            search_provider = cfg.value_json.get("web_search_provider", search_provider)
            if "allow_dev_extractive_mode" in cfg.value_json:
                allow_dev = bool(cfg.value_json["allow_dev_extractive_mode"])

    return {
        "llm_provider": provider,
        "llm_model": model,
        "llm_configured": settings.is_llm_configured(provider),
        "web_search_provider": search_provider,
        "web_search_configured": settings.is_web_search_configured(search_provider),
        "allow_dev_extractive_mode": allow_dev,
    }


def get_chat_model(provider_override: Optional[str] = None, model_override: Optional[str] = None):
    """Instantiate a configured LangChain ChatModel without ever exposing secrets."""
    settings = get_settings()
    provider = (provider_override or settings.llm_provider or "openai").lower()
    model = model_override or settings.llm_model

    if not settings.is_llm_configured(provider):
        raise RuntimeError(
            f"LLM provider '{provider}' is not configured. Set the required environment variable."
        )

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model,
            api_key=settings.openai_api_key,
            temperature=0.1,
            timeout=settings.agent_timeout_seconds,
            max_retries=settings.max_agent_retries,
        )

    if provider in {"gemini", "google"}:
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=model,
            google_api_key=settings.gemini_api_key,
            temperature=0.1,
            timeout=settings.agent_timeout_seconds,
        )

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=model,
            api_key=settings.anthropic_api_key,
            temperature=0.1,
            timeout=settings.agent_timeout_seconds,
        )

    if provider == "openai_compatible":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model,
            api_key=settings.openai_compatible_api_key,
            base_url=settings.openai_compatible_base_url,
            temperature=0.1,
            timeout=settings.agent_timeout_seconds,
            max_retries=settings.max_agent_retries,
        )

    raise ValueError(f"Unsupported LLM provider: {provider}")
