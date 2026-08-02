"""Token-bucket rate limiter backed by Redis + an atomic Lua script.

Each caller (keyed by IP/user) owns a "bucket" of at most `capacity` tokens that
refills at `refill_rate` tokens/second. A request consumes one token; if the
bucket is empty the request is rejected with a computed Retry-After. The
check-refill-consume cycle runs inside a single Lua script so it is atomic under
concurrency (see token_bucket.lua).
"""

import time
from dataclasses import dataclass
from pathlib import Path

import redis.asyncio as aioredis

_LUA_PATH = Path(__file__).parent / "lua" / "token_bucket.lua"
_LUA_SCRIPT = _LUA_PATH.read_text(encoding="utf-8")


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: float  # tokens left after this call
    retry_after: float  # seconds until the next token (0 when allowed)


class TokenBucket:
    def __init__(
        self,
        redis: aioredis.Redis,
        capacity: int,
        refill_rate: float,
        namespace: str = "rl:tb",
    ) -> None:
        self.redis = redis
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.namespace = namespace
        # register_script uses EVALSHA (falling back to EVAL) under the hood.
        self._script = redis.register_script(_LUA_SCRIPT)

    def _key(self, identity: str) -> str:
        return f"{self.namespace}:{identity}"

    async def consume(self, identity: str, tokens: int = 1) -> RateLimitResult:
        # Idle buckets expire once they'd have fully refilled (nothing to lose,
        # since a cold bucket starts full anyway). Minimum 60s.
        ttl = max(60, int(self.capacity / self.refill_rate) + 1)
        now = time.time()
        allowed, remaining_milli, retry_milli = await self._script(
            keys=[self._key(identity)],
            args=[self.capacity, self.refill_rate, now, tokens, ttl],
        )
        return RateLimitResult(
            allowed=bool(allowed),
            remaining=remaining_milli / 1000.0,
            retry_after=retry_milli / 1000.0,
        )
