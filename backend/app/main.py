import logging
import time
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api.v1 import (
    auth,
    organizations,
    repositories,
    pull_requests,
    reviews,
    webhooks,
    analytics,
    ai_reviews,
)
from app.config import settings
from app.core.exceptions import CodeSentinelException
from app.core.rate_limit import limiter
from app.db.session import init_db, close_db

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Startup guard — catch dangerous defaults before they reach users
# ─────────────────────────────────────────────────────────────────────────────
_INSECURE_DEFAULTS = {
    "SECRET_KEY": {"your-secret-key-change-in-production", "dev-secret-key-change-in-production"},
}

def _check_config() -> None:
    if settings.ENVIRONMENT == "production":
        for field, bad_values in _INSECURE_DEFAULTS.items():
            current = getattr(settings, field, "")
            if current in bad_values:
                raise RuntimeError(
                    f"[CONFIG] {field} is still the insecure default. "
                    "Set a strong value before running in production."
                )
        if not settings.LLM_API_KEY and settings.LLM_PROVIDER != "local":
            raise RuntimeError("[CONFIG] LLM_API_KEY must be set in production.")


# ─────────────────────────────────────────────────────────────────────────────
# Lifespan
# ─────────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    _check_config()
    logging.basicConfig(
        level=logging.DEBUG if settings.DEBUG else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    )
    logger.info("Starting %s v%s [%s]", settings.APP_NAME, settings.APP_VERSION, settings.ENVIRONMENT)
    await init_db()
    logger.info("Database initialised")

    yield
    logger.info("Shutting down…")
    await close_db()


# ─────────────────────────────────────────────────────────────────────────────
# App factory
# ─────────────────────────────────────────────────────────────────────────────
# Docs are only exposed in non-production environments
_is_prod = settings.ENVIRONMENT == "production"

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered GitHub code review and developer intelligence platform",
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
    lifespan=lifespan,
)

# ─────────────────────────────────────────────────────────────────────────────
# Middleware
# ─────────────────────────────────────────────────────────────────────────────
# Attach limiter state at import time (not in lifespan) so test transports
# that skip startup events still see it
app.state.limiter = limiter

app.add_middleware(SlowAPIMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next: Callable) -> Response:
    """Log each request with method, path, status, and latency."""
    start = time.monotonic()
    request_id = request.headers.get("X-Request-ID", "-")

    response: Response = await call_next(request)

    duration_ms = (time.monotonic() - start) * 1000
    logger.info(
        "%s %s → %d  (%.1f ms) [%s]",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        request_id,
    )

    response.headers["X-Request-ID"] = request_id
    return response


# ─────────────────────────────────────────────────────────────────────────────
# Exception handlers
# ─────────────────────────────────────────────────────────────────────────────
@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return _rate_limit_exceeded_handler(request, exc)


@app.exception_handler(CodeSentinelException)
async def codesentinel_exception_handler(request: Request, exc: CodeSentinelException):
    from fastapi.responses import JSONResponse
    logger.warning("CodeSentinelException %d: %s", exc.status_code, exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    from fastapi.responses import JSONResponse
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


# ─────────────────────────────────────────────────────────────────────────────
# Health & root
# ─────────────────────────────────────────────────────────────────────────────
@app.get("/health", include_in_schema=False)
async def health_check():
    return {"status": "healthy", "service": settings.APP_NAME, "version": settings.APP_VERSION}


@app.get("/", include_in_schema=False)
async def root():
    return {"service": settings.APP_NAME, "version": settings.APP_VERSION}


# ─────────────────────────────────────────────────────────────────────────────
# Routers
# ─────────────────────────────────────────────────────────────────────────────
app.include_router(auth.router,          prefix=settings.API_V1_PREFIX, tags=["auth"])
app.include_router(organizations.router, prefix=f"{settings.API_V1_PREFIX}/organizations", tags=["organizations"])
app.include_router(repositories.router,  prefix=settings.API_V1_PREFIX, tags=["repositories"])
app.include_router(pull_requests.router, prefix=settings.API_V1_PREFIX, tags=["pull-requests"])
app.include_router(reviews.router,       prefix=settings.API_V1_PREFIX, tags=["reviews"])
app.include_router(webhooks.router,      prefix=settings.API_V1_PREFIX, tags=["webhooks"])
app.include_router(analytics.router,     prefix=settings.API_V1_PREFIX, tags=["analytics"])
app.include_router(ai_reviews.router,    prefix=settings.API_V1_PREFIX, tags=["ai-reviews"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=settings.DEBUG)
