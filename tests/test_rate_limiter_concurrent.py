"""The headline concurrency test: the Lua-atomic bucket must NEVER let more than
`capacity` requests through when many fire simultaneously."""

import asyncio

import pytest

from app.ratelimit.token_bucket import TokenBucket


@pytest.mark.asyncio
async def test_no_overshoot_under_concurrency(redis_client):
    capacity = 20
    concurrent = 200
    bucket = TokenBucket(redis_client, capacity=capacity, refill_rate=0.0001)

    results = await asyncio.gather(
        *(bucket.consume("hammer") for _ in range(concurrent))
    )
    allowed = sum(1 for r in results if r.allowed)

    # If the check-and-decrement weren't atomic, allowed would exceed capacity.
    assert allowed == capacity


@pytest.mark.asyncio
async def test_concurrent_independent_identities_each_get_capacity(redis_client):
    capacity = 3
    bucket = TokenBucket(redis_client, capacity=capacity, refill_rate=0.0001)

    async def hit(identity):
        return [
            (await bucket.consume(identity)).allowed for _ in range(capacity + 2)
        ]

    a, b = await asyncio.gather(hit("alice"), hit("bob"))
    assert sum(a) == capacity
    assert sum(b) == capacity
