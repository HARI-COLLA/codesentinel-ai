"""
Rate limiting for CodeSentinel AI.

Uses slowapi (Starlette wrapper for limits library) with Redis as backend.
Limits are applied per authenticated user ID where available, falling back
to the client IP for public endpoints.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address
from fastapi import Request


def _get_rate_limit_key(request: Request) -> str:
    """
    Use the authenticated user ID when available; fall back to IP.
    This prevents shared IPs (NAT, proxies) from hitting each other's limits.
    """
    # The JWT dependency sets request.state.user_id if auth succeeded
    user_id = getattr(request.state, "user_id", None)
    if user_id:
        return f"user:{user_id}"
    return get_remote_address(request)


# Global limiter instance — imported by routers that need rate limiting
limiter = Limiter(
    key_func=_get_rate_limit_key,
    default_limits=["200/minute"],
    storage_uri=None,  # Will be set from settings at startup if Redis is available
)


# ─── Limit constants (use as decorator arguments) ────────────────────────────
AI_REVIEW_LIMIT   = "10/minute"      # LLM calls are expensive
AUTH_LIMIT        = "20/minute"      # Login / register brute-force protection
WEBHOOK_LIMIT     = "120/minute"     # GitHub can send many webhook events
ANALYTICS_LIMIT   = "60/minute"
DEFAULT_API_LIMIT = "200/minute"
