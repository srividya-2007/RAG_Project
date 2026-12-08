from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[3]  # backend/
ROOT_DIR = BASE_DIR.parent


class Settings(BaseSettings):
    """Application settings sourced strictly from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BASE_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ResearchIQ"
    environment: str = "development"
    debug: bool = False
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security & Auth
    jwt_secret_key: str = Field(
        default="dev-only-jwt-secret-change-before-production-deployment-key-01"
    )
    jwt_refresh_secret_key: str = Field(
        default="dev-only-refresh-secret-change-before-production-deployment-key-02"
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    password_lockout_threshold: int = 5
    password_lockout_minutes: int = 15
    rate_limit_per_minute: int = 120
    auth_rate_limit_per_minute: int = 20

    # Development behavior flags
    allow_dev_extractive_mode: bool = True
    dev_show_auth_tokens: bool = True

    # Database & Caching
    database_url: str = "postgresql+psycopg://researchiq:researchiq_dev_password@localhost:5432/researchiq"
    redis_url: str = ""

    # Vector Storage & Uploads
    chroma_persist_dir: str = str(ROOT_DIR / "data" / "chroma")
    chroma_host: str = ""
    chroma_port: int = 8001
    embedding_model: str = "all-MiniLM-L6-v2"
    upload_dir: str = str(ROOT_DIR / "data" / "uploads")
    max_upload_size_mb: int = 25

    # LLM Providers (secrets kept strictly in backend env vars)
    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: str = ""

    # Web Search Providers
    web_search_provider: str = "tavily"
    tavily_api_key: str = ""
    serper_api_key: str = ""
    brave_search_api_key: str = ""

    # SMTP
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@researchiq.org"

    # Admin provisioning
    admin_provision_secret: str = "change-this-admin-provision-secret"

    # Execution guardrails
    max_agent_retries: int = 2
    max_graph_steps: int = 15
    agent_timeout_seconds: int = 90

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    def get_active_llm_key(self, provider: Optional[str] = None) -> str:
        target = (provider or self.llm_provider or "").lower()
        mapping = {
            "openai": self.openai_api_key,
            "gemini": self.gemini_api_key,
            "google": self.gemini_api_key,
            "anthropic": self.anthropic_api_key,
            "openai_compatible": self.openai_compatible_api_key,
        }
        return mapping.get(target, "").strip()

    def is_llm_configured(self, provider: Optional[str] = None) -> bool:
        target = (provider or self.llm_provider or "").lower()
        key = self.get_active_llm_key(target)
        if target == "openai_compatible":
            return bool(key and self.openai_compatible_base_url.strip())
        return bool(key)

    def is_web_search_configured(self, provider: Optional[str] = None) -> bool:
        target = (provider or self.web_search_provider or "").lower()
        mapping = {
            "tavily": self.tavily_api_key,
            "serper": self.serper_api_key,
            "brave": self.brave_search_api_key,
        }
        return bool(mapping.get(target, "").strip())

    def is_smtp_configured(self) -> bool:
        if not self.smtp_host.strip():
            return False
        if self.smtp_user.strip() and not self.smtp_password.strip():
            return False
        return True

    def missing_env_vars_summary(self) -> List[dict]:
        """Return safe diagnostics describing required env vars without exposing secrets."""
        items = []
        llm_var_map = {
            "openai": "OPENAI_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "openai_compatible": "OPENAI_COMPATIBLE_API_KEY & OPENAI_COMPATIBLE_BASE_URL",
        }
        if not self.is_llm_configured():
            items.append(
                {
                    "component": "LLM Provider",
                    "provider": self.llm_provider,
                    "required_env_var": llm_var_map.get(self.llm_provider.lower(), "OPENAI_API_KEY"),
                    "configured": False,
                    "impact": "LLM synthesis, structured analysis, and AI report drafting require an external API key. Development extractive RAG mode remains available when enabled.",
                }
            )
        search_var_map = {
            "tavily": "TAVILY_API_KEY",
            "serper": "SERPER_API_KEY",
            "brave": "BRAVE_SEARCH_API_KEY",
        }
        if not self.is_web_search_configured():
            items.append(
                {
                    "component": "Web Search API",
                    "provider": self.web_search_provider,
                    "required_env_var": search_var_map.get(
                        self.web_search_provider.lower(), "TAVILY_API_KEY"
                    ),
                    "configured": False,
                    "impact": "External Web Research Agent cannot query live web sources without a configured search API key.",
                }
            )
        if not self.is_smtp_configured():
            missing_smtp_vars = (
                "SMTP_PASSWORD (Gmail App Password)"
                if self.smtp_host.strip() and self.smtp_user.strip() and not self.smtp_password.strip()
                else "SMTP_HOST, SMTP_USER, SMTP_PASSWORD"
            )
            items.append(
                {
                    "component": "Email Delivery (SMTP)",
                    "provider": "smtp",
                    "required_env_var": missing_smtp_vars,
                    "configured": False,
                    "impact": "Verification and password reset emails are recorded in server logs / dev outbox preview instead of being sent via SMTP.",
                }
            )
        return items


@lru_cache
def get_settings() -> Settings:
    return Settings()
