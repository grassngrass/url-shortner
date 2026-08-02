"""Redis cache-aside helpers for the redirect hot path.

WHY CACHE-ASIDE (lazy loading) rather than write-through:
    Redirects are read-heavy and the working set is small (a minority of links
    get the vast majority of traffic). Cache-aside populates Redis only for codes
    that are actually requested, so we never waste memory caching links nobody
    visits — which write-through would do by caching on every create. It also
    fails open: if Redis is down we simply miss and read Postgres. The cost is a
    one-request penalty on the first (cold) access to each code.
"""

import json
from datetime import datetime, timezone

import redis.asyncio as aioredis

from app.config import get_settings

_PREFIX = "link:"


def _key(code: str) -> str:
    return f"{_PREFIX}{code}"


async def get_cached(redis: aioredis.Redis, code: str) -> dict | None:
    """Return {'long_url', 'expires_at'} for a code, or None on a cache miss."""
    raw = await redis.get(_key(code))
    if raw is None:
        return None
    return json.loads(raw)


async def set_cached(
    redis: aioredis.Redis,
    code: str,
    long_url: str,
    expires_at: datetime | None,
) -> None:
    """Populate the cache. TTL is capped by the link's own remaining lifetime."""
    settings = get_settings()
    ttl = settings.cache_ttl_seconds
    exp_epoch: float | None = None
    if expires_at is not None:
        exp_epoch = expires_at.timestamp()
        remaining = int(exp_epoch - datetime.now(timezone.utc).timestamp())
        if remaining <= 0:
            return  # already expired; nothing to cache
        ttl = min(ttl, remaining)
    value = json.dumps({"long_url": long_url, "expires_at": exp_epoch})
    await redis.set(_key(code), value, ex=ttl)


async def invalidate(redis: aioredis.Redis, code: str) -> None:
    await redis.delete(_key(code))


def is_expired(exp_epoch: float | None) -> bool:
    if exp_epoch is None:
        return False
    return datetime.now(timezone.utc).timestamp() >= exp_epoch
