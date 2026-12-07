from __future__ import annotations

import logging
from typing import Any, List, Optional

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def perform_web_search(
    query: str,
    *,
    provider_override: Optional[str] = None,
    max_results: int = 5,
) -> dict[str, Any]:
    """
    Query the configured external Web Search API (Tavily, Serper, or Brave).
    Returns honest configuration state if no API key is configured; never fabricates URLs.
    """
    settings = get_settings()
    provider = (provider_override or settings.web_search_provider or "tavily").lower()

    if not settings.is_web_search_configured(provider):
        env_var = {
            "tavily": "TAVILY_API_KEY",
            "serper": "SERPER_API_KEY",
            "brave": "BRAVE_SEARCH_API_KEY",
        }.get(provider, "TAVILY_API_KEY")
        return {
            "configured": False,
            "provider": provider,
            "required_env_var": env_var,
            "message": f"External web search API key ({env_var}) is not configured.",
            "results": [],
        }

    try:
        with httpx.Client(timeout=20.0) as client:
            if provider == "tavily":
                resp = client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": settings.tavily_api_key,
                        "query": query,
                        "search_depth": "advanced",
                        "max_results": max_results,
                        "include_answer": False,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                results = [
                    {
                        "title": r.get("title") or "Web Source",
                        "url": r.get("url") or "",
                        "snippet": r.get("content") or "",
                        "publication_date": r.get("published_date"),
                        "score": round(float(r.get("score") or 0.75), 4),
                    }
                    for r in data.get("results", [])
                    if r.get("url")
                ]
                return {"configured": True, "provider": "tavily", "results": results}

            if provider == "serper":
                resp = client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": settings.serper_api_key},
                    json={"q": query, "num": max_results},
                )
                resp.raise_for_status()
                data = resp.json()
                results = [
                    {
                        "title": r.get("title") or "Web Source",
                        "url": r.get("link") or "",
                        "snippet": r.get("snippet") or "",
                        "publication_date": r.get("date"),
                        "score": round(max(0.5, 1.0 - idx * 0.08), 4),
                    }
                    for idx, r in enumerate(data.get("organic", [])[:max_results])
                    if r.get("link")
                ]
                return {"configured": True, "provider": "serper", "results": results}

            if provider == "brave":
                resp = client.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    headers={"X-Subscription-Token": settings.brave_search_api_key},
                    params={"q": query, "count": max_results},
                )
                resp.raise_for_status()
                data = resp.json()
                results = [
                    {
                        "title": r.get("title") or "Web Source",
                        "url": r.get("url") or "",
                        "snippet": r.get("description") or "",
                        "publication_date": r.get("age"),
                        "score": round(max(0.5, 1.0 - idx * 0.08), 4),
                    }
                    for idx, r in enumerate(data.get("web", {}).get("results", [])[:max_results])
                    if r.get("url")
                ]
                return {"configured": True, "provider": "brave", "results": results}
    except Exception as exc:
        logger.warning("Web search provider '%s' error: %s", provider, exc)
        return {
            "configured": True,
            "provider": provider,
            "error": str(exc),
            "results": [],
        }

    return {"configured": False, "provider": provider, "results": []}
