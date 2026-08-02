"""FastAPI dependency that applies the token bucket to an endpoint.

Keyed by client IP (first hop of X-Forwarded-For when behind a proxy). If an
API key is present we key by that instead, so authenticated callers get their
own bucket regardless of source IP. On exhaustion we raise 429 with Retry-After.
"""

import math

from fastapi import HTTPException, Request, status

from app.logging_config import get_logger

log = get_logger("ratelimit")


def _identity(request: Request) -> str:
    api_key = request.headers.get("x-api-key")
    if api_key:
        return f"key:{api_key}"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return f"ip:{forwarded.split(',')[0].strip()}"
    ip = request.client.host if request.client else "unknown"
    return f"ip:{ip}"


async def rate_limit(request: Request) -> None:
    limiter = getattr(request.app.state, "limiter", None)
    if limiter is None:  # limiter not configured (e.g. some unit tests)
        return
    identity = _identity(request)
    result = await limiter.consume(identity)
    if not result.allowed:
        retry_after = max(1, math.ceil(result.retry_after))
        log.info("rate_limited", identity=identity, retry_after=retry_after)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please slow down.",
            headers={"Retry-After": str(retry_after)},
        )
