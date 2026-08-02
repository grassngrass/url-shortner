# Load Testing the Rate Limiter

Two ways to demonstrate the token bucket holding under burst traffic: a small
self-contained async script (no extra services) and a Locust setup for sustained
load with a live UI.

## 1. Async burst script

Fires N concurrent `POST /api/shorten` requests from one client (one IP → one
bucket) and tallies the responses.

```bash
# app + datastores running (docker-compose up, or uvicorn + docker postgres/redis)
python -m loadtest.burst --url http://localhost:8000 --requests 100
```

### Sample result (default bucket: capacity 10, refill 1/sec)

```
Fired 100 concurrent requests in 1.94s
  201 Created         : 10
  429 Too Many Requests: 90

Expectation: ~capacity requests succeed (201), the rest are throttled (429).
If 201s exceed capacity, the limiter is leaking.
```

**Reading it:** exactly **10** requests succeeded — the bucket capacity — and the
other **90** got `429 Too Many Requests`. Not 11, not 9: the Lua script makes the
check-and-decrement atomic, so 100 requests racing for the last tokens can never
overspend. This is the same property asserted by
`tests/test_rate_limiter_concurrent.py`, here shown end-to-end over HTTP.

Wait ~10 seconds (refill = 1 token/sec) and a fresh burst will again let ~10
through, demonstrating steady-state refill.

## 2. Locust (sustained load + UI)

```bash
pip install locust   # already in requirements.txt
locust -f loadtest/locustfile.py --host http://localhost:8000
# open http://localhost:8089, set users + spawn rate, Start
```

Headless:

```bash
locust -f loadtest/locustfile.py --host http://localhost:8000 \
    --headless -u 50 -r 20 -t 30s
```

Each simulated user shares the server's per-IP bucket (all traffic from one
host), so once the burst allowance is spent you'll see `/api/shorten` settle into
a steady trickle of `201`s at the refill rate with the rest returning `429`. The
`locustfile` treats `429` as an expected outcome (the limiter working), not a
failure. `/health` stays fast throughout since it isn't rate limited.

## Tuning

Change the bucket via environment variables and restart the app:

- `RATE_LIMIT_CAPACITY` — burst size (how many succeed at once)
- `RATE_LIMIT_REFILL_PER_SEC` — sustained requests/sec

e.g. `RATE_LIMIT_CAPACITY=50 RATE_LIMIT_REFILL_PER_SEC=5` → burst of 50, then 5/s.
