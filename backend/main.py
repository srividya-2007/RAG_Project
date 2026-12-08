from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.router import api_router
from app.api.ws import router as ws_router
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.redis_client import redis_coordinator
from app.database.base import Base
from app.database.seed import seed_roles_and_permissions
from app.database.session import SessionLocal, engine
from app.security.api_usage_middleware import ApiUsageMiddleware
from app.security.headers import SecurityHeadersMiddleware
from app.security.rate_limit import RateLimitMiddleware

settings = get_settings()
setup_logging("DEBUG" if settings.debug else "INFO")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure tables exist when running in dev/docker before alembic or first boot, and seed RBAC roles
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_roles_and_permissions(db)
        finally:
            db.close()
    except Exception as exc:
        import logging

        logging.getLogger(__name__).warning("Database initialization deferred/failed: %s", exc)

    redis_coordinator.connect()
    yield


app = FastAPI(
    title="ResearchIQ — Multi-Agent Research & Intelligence Assistant API",
    version="1.0.0",
    description=(
        "Enterprise multi-agent AI research, ChromaDB hybrid RAG, RBAC, security monitoring, "
        "and real-time analytics platform."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# Middlewares (outermost added last)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(ApiUsageMiddleware)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "status_code": exc.status_code},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    encoded_errors = jsonable_encoder(
        exc.errors(),
        custom_encoder={Exception: lambda e: str(e)},
    )
    messages = []
    for err in encoded_errors:
        msg = str(err.get("msg", "Validation error")).removeprefix("Value error, ")
        loc = [str(part) for part in err.get("loc", []) if part != "body"]
        field_prefix = f"{'.'.join(loc)}: " if loc else ""
        messages.append(f"{field_prefix}{msg}")
    return JSONResponse(
        status_code=422,
        content={
            "detail": "; ".join(messages) if messages else "Validation failed for request payload.",
            "errors": encoded_errors,
            "status_code": 422,
        },
    )


app.include_router(api_router, prefix="/api")
app.include_router(ws_router)


@app.get("/")
def root() -> dict:
    return {
        "name": settings.app_name,
        "docs": "/docs",
        "health": "/api/health",
    }
