from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings
from app.core.redis_client import redis_coordinator
from app.database.session import SessionLocal
from app.security.audit import record_security_event


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Sliding-window rate limiter backed by Redis when available, or in-memory fallback.
    Logs blocked 429 requests into security_events for real-time monitoring.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if not path.startswith("/api") or path == "/api/health":
            return await call_next(request)

        settings = get_settings()
        client_ip = request.client.host if request.client else "unknown"
        is_auth_route = path.startswith("/api/auth/")
        limit = (
            settings.auth_rate_limit_per_minute
            if is_auth_route
            else settings.rate_limit_per_minute
        )
        bucket_key = f"rl:{'auth' if is_auth_route else 'api'}:{client_ip}"
        allowed, remaining = redis_coordinator.check_rate_limit(bucket_key, limit=limit, window_seconds=60)

        if not allowed:
            db = SessionLocal()
            try:
                record_security_event(
                    db,
                    event_type="rate_limit_exceeded",
                    severity="medium",
                    review_status="requires_review",
                    description=(
                        f"Request blocked by rate limiter ({limit}/min) from IP {client_ip} on {path}."
                    ),
                    ip_address=client_ip,
                    endpoint=path,
                    metadata={"limit_per_minute": limit, "method": request.method},
                )
            finally:
                db.close()

            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded. Please wait before retrying.",
                    "code": "RATE_LIMIT_EXCEEDED",
                },
                headers={"X-RateLimit-Remaining": "0", "Retry-After": "60"},
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
