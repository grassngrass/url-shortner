# Rate Limiting: Design & Trade-offs

This project ships a **token bucket** limiter (default, wired onto
`POST /api/shorten`) and a **sliding window log** limiter as an alternative
module. Both are implemented from scratch on Redis with a **Lua script** so the
check-and-update is atomic.

## Why atomicity needs Lua

A limiter's core operation is *read counter → decide → write counter*. If those
are three separate Redis commands, two concurrent requests can both read the
same "1 token left" and both proceed — the limit leaks under load. Redis runs a
Lua script as a single, uninterruptible unit, so the read/decide/write happens
with no other command interleaved. This is the property our concurrency test
verifies: firing `N` parallel requests at a bucket of capacity `C` lets through
**exactly** `C`, never more.

## The three algorithms

### Fixed window
Count requests per calendar window (e.g. per minute); reset the counter at the
boundary. **Cheapest** (one counter, one `INCR`). **Flaw:** a caller can send
`limit` requests at 11:59:59 and `limit` more at 12:00:00 — up to **2× the limit**
across the boundary (the "burst at the seam" problem).

### Sliding window log (`sliding_window.py`)
Store a timestamp per request in a sorted set; on each call, evict entries older
than the window and count the rest. **Exact** rolling-window enforcement, no seam
burst. **Cost:** memory is O(requests-in-window) per caller — a heavy caller
stores one entry per request. Best when you need precise counts and volumes are
moderate.

### Token bucket (`token_bucket.py`, default)
A bucket holds up to `capacity` tokens and refills at `refill_rate`/sec; each
request spends one token. **Allows controlled bursts** (up to `capacity`) while
bounding the sustained rate to the refill rate. **State is O(1) per caller** (two
numbers: token count + last-refill timestamp) regardless of traffic. It maps
naturally onto "X requests/sec with a burst allowance of Y".

## Why token bucket is the default here

- **O(1) memory per caller** — two fields in a hash, not one entry per request.
  That matters for a shortener where a burst of automated creates is the exact
  abuse we're guarding against.
- **Burst-friendly but bounded** — legitimate users who paste a few URLs at once
  aren't punished, yet sustained abuse is throttled to `refill_rate`.
- **Clean Retry-After** — remaining-token math yields exactly how long until the
  next token, which we return in the `429` response and the UI counts down from.

## When you'd pick differently

| Need | Pick |
| --- | --- |
| Absolute minimum cost, seam burst acceptable | Fixed window |
| Exact "no more than N per rolling T", volumes moderate | Sliding window log |
| Sustained rate + burst allowance, O(1) state, high volume | **Token bucket** |
| Approximate sliding window at fixed-window cost | Sliding window *counter* (weighted 2-bucket approximation — a natural next step) |

## Configuration

`RATE_LIMIT_CAPACITY` (bucket size / max burst) and `RATE_LIMIT_REFILL_PER_SEC`
(sustained rate) are environment variables. Defaults: capacity `10`, refill
`1/sec` — i.e. burst of 10, then one request per second. The limiter keys by
API key if `X-Api-Key` is present, otherwise by client IP.
