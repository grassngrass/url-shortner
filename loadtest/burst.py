"""Async burst load test for the rate limiter.

Fires N concurrent POST /api/shorten requests from a single client (one IP, so
one token bucket) and reports how many got 201 vs 429. With the default bucket
(capacity 10, refill 1/sec) a burst of, say, 100 should yield ~10 x 201 and the
rest 429 — visible proof the limiter holds under burst traffic.

Usage:
    python -m loadtest.burst --url http://localhost:8000 --requests 100
"""

import argparse
import asyncio
import time
from collections import Counter

import httpx


async def _one(client: httpx.AsyncClient, base: str) -> int:
    r = await client.post(f"{base}/api/shorten", json={"url": "https://example.com"})
    return r.status_code


async def run(base: str, n: int) -> None:
    async with httpx.AsyncClient(timeout=10) as client:
        start = time.perf_counter()
        codes = await asyncio.gather(*(_one(client, base) for _ in range(n)))
        elapsed = time.perf_counter() - start

    tally = Counter(codes)
    print(f"\nFired {n} concurrent requests in {elapsed:.2f}s")
    print(f"  201 Created         : {tally.get(201, 0)}")
    print(f"  429 Too Many Requests: {tally.get(429, 0)}")
    other = {k: v for k, v in tally.items() if k not in (201, 429)}
    if other:
        print(f"  other               : {other}")
    print(
        "\nExpectation: ~capacity requests succeed (201), the rest are throttled "
        "(429). If 201s exceed capacity, the limiter is leaking."
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--requests", type=int, default=100)
    args = ap.parse_args()
    asyncio.run(run(args.url.rstrip("/"), args.requests))


if __name__ == "__main__":
    main()
