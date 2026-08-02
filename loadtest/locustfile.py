"""Locust load test.

Run the web UI:
    locust -f loadtest/locustfile.py --host http://localhost:8000
then open http://localhost:8089 and set users/spawn rate.

Headless (e.g. 50 users, 20/s spawn, 30s):
    locust -f loadtest/locustfile.py --host http://localhost:8000 \
        --headless -u 50 -r 20 -t 30s

Watch the failure/response panel: once a user's bucket empties, /api/shorten
starts returning 429 (Locust counts non-2xx as failures unless caught). The
redirect and stats endpoints are not rate limited and should stay fast.
"""

from locust import HttpUser, between, task


class ShortenerUser(HttpUser):
    wait_time = between(0.1, 0.5)

    @task(4)
    def shorten(self):
        with self.client.post(
            "/api/shorten",
            json={"url": "https://example.com/load"},
            catch_response=True,
        ) as resp:
            if resp.status_code in (201, 429):
                resp.success()  # 429 is the limiter working as designed
            else:
                resp.failure(f"unexpected {resp.status_code}")

    @task(1)
    def health(self):
        self.client.get("/health")
