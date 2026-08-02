"""Unit tests for token-bucket behaviour (requires Redis)."""

import asyncio

import pytest

from app.ratelimit.token_bucket import TokenBucket


@pytest.mark.asyncio
async def test_burst_capped_at_capacity(redis_client):
    # No refill during the test window: exactly `capacity` should pass.
    bucket = TokenBucket(redis_client, capacity=5, refill_rate=0.0001)
    results = [await bucket.consume("user-a") for _ in range(8)]
    allowed = [r.allowed for r in results]
    assert allowed[:5] == [True] * 5
    assert allowed[5:] == [False] * 3


@pytest.mark.asyncio
async def test_denied_reports_retry_after(redis_client):
    bucket = TokenBucket(redis_client, capacity=1, refill_rate=2.0)
    first = await bucket.consume("user-b")
    second = await bucket.consume("user-b")
    assert first.allowed is True
    assert second.allowed is False
    # 1 token / 2 per sec ≈ 0.5s until next token.
    assert 0 < second.retry_after <= 0.6


@pytest.mark.asyncio
async def test_refills_over_time(redis_client):
    bucket = TokenBucket(redis_client, capacity=1, refill_rate=20.0)
    assert (await bucket.consume("user-c")).allowed is True
    assert (await bucket.consume("user-c")).allowed is False  # empty now
    await asyncio.sleep(0.2)  # 20/sec * 0.2s = ~4 tokens, capped at 1
    assert (await bucket.consume("user-c")).allowed is True


@pytest.mark.asyncio
async def test_partial_refill_over_idle_is_capped(redis_client):
    # Drain fully, idle for a known interval, and confirm the bucket refilled
    # by ~ (rate * idle) tokens — not back to nothing, and not above capacity.
    bucket = TokenBucket(redis_client, capacity=5, refill_rate=10.0)
    for _ in range(5):
        await bucket.consume("user-d")
    assert (await bucket.consume("user-d")).allowed is False  # empty

    await asyncio.sleep(0.35)  # 10/sec * 0.35s ≈ 3.5 tokens refilled (< capacity)

    allowed = 0
    for _ in range(5):
        if (await bucket.consume("user-d")).allowed:
            allowed += 1
    # Proves refill happened (was 0) AND stayed below the 5-token capacity.
    assert 2 <= allowed <= 4


@pytest.mark.asyncio
async def test_buckets_are_isolated_per_identity(redis_client):
    bucket = TokenBucket(redis_client, capacity=1, refill_rate=0.0001)
    assert (await bucket.consume("x")).allowed is True
    assert (await bucket.consume("y")).allowed is True  # different key, own bucket
    assert (await bucket.consume("x")).allowed is False
