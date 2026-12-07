from __future__ import annotations

import logging
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.database.session import SessionLocal
from app.models import ApiUsage

logger = logging.getLogger(__name__)


class ApiUsageMiddleware(BaseHTTPMiddleware):
    """Persist real HTTP latency, status codes, and endpoint metrics to api_usage."""

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if not path.startswith("/api") or path in {"/api/health", "/api/docs", "/api/openapi.json"}:
            return await call_next(request)

        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

        try:
            db = SessionLocal()
            try:
                user_id = getattr(request.state, "user_id", None)
                org_id = getattr(request.state, "organization_id", None)
                tokens = int(getattr(request.state, "tokens_consumed", 0) or 0)
                model_name = getattr(request.state, "model_name", None)
                provider = getattr(request.state, "provider", None)
                db.add(
                    ApiUsage(
                        user_id=user_id,
                        organization_id=org_id,
                        endpoint=path[:250],
                        method=request.method,
                        status_code=response.status_code,
                        response_time_ms=elapsed_ms,
                        tokens_consumed=tokens,
                        model_name=model_name,
                        provider=provider,
                    )
                )
                db.commit()
            finally:
                db.close()
        except Exception as exc:
            logger.debug("Failed to record ApiUsage row: %s", exc)

        return response
