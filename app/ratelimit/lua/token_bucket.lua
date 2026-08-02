-- Atomic token-bucket check-and-consume.
--
-- WHY LUA: the read (current tokens), the refill computation, and the write
-- (new token count) must happen as one indivisible step. Redis executes a Lua
-- script atomically — no other command runs in between — so two concurrent
-- requests can never both read "1 token left" and both consume it. Doing this
-- with separate GET/SET commands from the app would be a classic race.
--
-- KEYS[1] = bucket key (e.g. "rl:tb:1.2.3.4")
-- ARGV[1] = capacity            (max tokens, bucket size)
-- ARGV[2] = refill_rate         (tokens added per second)
-- ARGV[3] = now                 (client time, seconds, may be fractional)
-- ARGV[4] = requested           (tokens this call wants, usually 1)
-- ARGV[5] = ttl                 (seconds to keep an idle bucket before expiry)
--
-- Returns { allowed(0|1), tokens_remaining_milli, retry_after_milli }
-- (milli = value * 1000, because Redis truncates Lua numbers to integers on
--  return; the caller divides by 1000 to recover fractional seconds/tokens.)

local key      = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill   = tonumber(ARGV[2])
local now      = tonumber(ARGV[3])
local requested = tonumber(ARGV[4])
local ttl      = tonumber(ARGV[5])

local bucket = redis.call('HMGET', key, 'tokens', 'ts')
local tokens = tonumber(bucket[1])
local ts     = tonumber(bucket[2])

if tokens == nil then
  -- Cold bucket: start full.
  tokens = capacity
  ts = now
end

-- Refill based on elapsed time, capped at capacity.
local elapsed = now - ts
if elapsed < 0 then elapsed = 0 end
tokens = math.min(capacity, tokens + elapsed * refill)

local allowed = 0
local retry_after = 0.0
if tokens >= requested then
  allowed = 1
  tokens = tokens - requested
else
  -- How long until enough tokens accumulate for this request.
  if refill > 0 then
    retry_after = (requested - tokens) / refill
  end
end

redis.call('HSET', key, 'tokens', tokens, 'ts', now)
redis.call('EXPIRE', key, ttl)

return {
  allowed,
  math.floor(tokens * 1000),
  math.ceil(retry_after * 1000),
}
