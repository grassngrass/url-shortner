"""Integration tests for the cache-aside redirect flow (requires PG + Redis)."""

import pytest
from sqlalchemy import text

from app import cache
from app.database import get_sessionmaker


@pytest.mark.asyncio
async def test_cache_populated_on_miss_then_served_on_hit(client, redis_client):
    # Create a link.
    resp = await client.post("/api/shorten", json={"url": "https://example.com/a"})
    assert resp.status_code == 201
    code = resp.json()["short_code"]

    # Nothing cached yet (cold).
    assert await cache.get_cached(redis_client, code) is None

    # First redirect: a MISS that should populate the cache on the way back.
    r1 = await client.get(f"/{code}", follow_redirects=False)
    assert r1.status_code == 302
    assert r1.headers["location"] == "https://example.com/a"

    cached = await cache.get_cached(redis_client, code)
    assert cached is not None
    assert cached["long_url"] == "https://example.com/a"

    # Now mutate the DB directly. A cache HIT must still serve the OLD value,
    # proving the second request never touched Postgres.
    async with get_sessionmaker()() as session:
        await session.execute(
            text("UPDATE links SET long_url = :u WHERE short_code = :c"),
            {"u": "https://changed.example.com", "c": code},
        )
        await session.commit()

    r2 = await client.get(f"/{code}", follow_redirects=False)
    assert r2.status_code == 302
    assert r2.headers["location"] == "https://example.com/a"  # served from cache


@pytest.mark.asyncio
async def test_unknown_code_404(client):
    r = await client.get("/does-not-exist", follow_redirects=False)
    assert r.status_code == 404
