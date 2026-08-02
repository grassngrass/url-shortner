"""Integration tests for the shorten API, alias races, expiry, stats, and the
HTTP-level rate limiter (requires PG + Redis)."""

import asyncio

import pytest


@pytest.mark.asyncio
async def test_shorten_returns_201_and_link(client):
    resp = await client.post("/api/shorten", json={"url": "https://example.org"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["long_url"] == "https://example.org"
    assert body["short_code"]
    assert body["short_url"].endswith(body["short_code"])


@pytest.mark.asyncio
async def test_invalid_url_is_400(client):
    for bad in ["not-a-url", "ftp://x.com", "javascript:alert(1)", ""]:
        resp = await client.post("/api/shorten", json={"url": bad})
        assert resp.status_code == 400, bad


@pytest.mark.asyncio
async def test_custom_alias(client):
    resp = await client.post(
        "/api/shorten",
        json={"url": "https://example.com", "custom_alias": "my-link"},
    )
    assert resp.status_code == 201
    assert resp.json()["short_code"] == "my-link"


@pytest.mark.asyncio
async def test_duplicate_alias_is_409(client):
    payload = {"url": "https://example.com", "custom_alias": "dup"}
    assert (await client.post("/api/shorten", json=payload)).status_code == 201
    assert (await client.post("/api/shorten", json=payload)).status_code == 409


@pytest.mark.asyncio
async def test_reserved_alias_is_400(client):
    resp = await client.post(
        "/api/shorten",
        json={"url": "https://example.com", "custom_alias": "api"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_concurrent_same_alias_only_one_wins(client):
    payload = {"url": "https://example.com", "custom_alias": "race"}
    # Fire two simultaneous creates for the same alias.
    r1, r2 = await asyncio.gather(
        client.post("/api/shorten", json=payload),
        client.post("/api/shorten", json=payload),
    )
    statuses = sorted([r1.status_code, r2.status_code])
    # Exactly one 201 (created) and one 409 (conflict) — the unique constraint
    # arbitrates; no way both succeed.
    assert statuses == [201, 409]


@pytest.mark.asyncio
async def test_expiry_returns_410(client):
    resp = await client.post(
        "/api/shorten",
        json={"url": "https://example.com/x", "expires_in_seconds": 1},
    )
    code = resp.json()["short_code"]
    # Immediately valid.
    assert (await client.get(f"/{code}", follow_redirects=False)).status_code == 302
    await asyncio.sleep(1.2)
    # Now expired.
    assert (await client.get(f"/{code}", follow_redirects=False)).status_code == 410


@pytest.mark.asyncio
async def test_stats_tracks_clicks(client):
    code = (
        await client.post("/api/shorten", json={"url": "https://example.com/s"})
    ).json()["short_code"]

    for _ in range(3):
        await client.get(f"/{code}", follow_redirects=False)

    # Click accounting is async; give background tasks a beat to commit.
    await asyncio.sleep(0.2)
    stats = (await client.get(f"/api/stats/{code}")).json()
    assert stats["short_code"] == code
    assert stats["click_count"] == 3
    assert stats["last_accessed"] is not None


@pytest.mark.asyncio
async def test_stats_unknown_is_404(client):
    assert (await client.get("/api/stats/nope")).status_code == 404


@pytest.mark.asyncio
async def test_rate_limit_returns_429_with_retry_after(client):
    # Default capacity is 10 (from .env). Fire enough to exhaust the bucket.
    statuses = []
    for _ in range(15):
        r = await client.post("/api/shorten", json={"url": "https://example.com"})
        statuses.append(r)
    codes = [r.status_code for r in statuses]
    assert 429 in codes
    throttled = next(r for r in statuses if r.status_code == 429)
    assert "retry-after" in {k.lower() for k in throttled.headers}
