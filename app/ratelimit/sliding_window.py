"""Sliding window log rate limiter — the ALTERNATIVE strategy (not wired by
default). Kept as a separate module for the token-bucket-vs-sliding-window
discussion in RATE_LIMITER.md.

Algorithm: keep a Redis sorted set per caller whose members are request
timestamps (score = timestamp). On each request we, atomically in Lua:
  1. drop entries older than (now - window),
  2. count what remains,
  3. if under the limit, add the new timestamp and allow; else reject.

This gives an exact rolling-window count (no fixed-boundary burst problem) at
the cost of storing one entry per request within the window.
"""

import time
from dataclasses import dataclass

import redis.asyncio as aioredis

_LUA = """
local key    = KEYS[1]
local now    = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit  = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
local count = redis.call('ZCARD', key)
if count < limit then
  redis.call('ZADD', key, now, member)
  redis.call('EXPIRE', key, math.ceil(window))
  return {1, limit - count - 1}
end
redis.call('EXPIRE', key, math.ceil(window))
return {0, 0}
"""


@dataclass(frozen=True)
class SlidingWindowResult:
    allowed: bool
    remaining: int


class SlidingWindowLog:
    def __init__(
        self,
        redis: aioredis.Redis,
        limit: int,
        window_seconds: float,
        namespace: str = "rl:sw",
    ) -> None:
        self.redis = redis
        self.limit = limit
        self.window = window_seconds
        self.namespace = namespace
        self._script = redis.register_script(_LUA)

    def _key(self, identity: str) -> str:
        return f"{self.namespace}:{identity}"

    async def consume(self, identity: str) -> SlidingWindowResult:
        now = time.time()
        # Unique member per request so identical-timestamp calls don't collide.
        member = f"{now:.6f}:{id(object())}"
        allowed, remaining = await self._script(
            keys=[self._key(identity)],
            args=[now, self.window, self.limit, member],
        )
        return SlidingWindowResult(allowed=bool(allowed), remaining=int(remaining))
