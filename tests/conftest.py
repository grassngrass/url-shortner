"""Shared pytest fixtures.

Integration tests need real Postgres + Redis (start them with
`docker-compose up -d postgres redis`). If a service is unreachable, the
dependent tests are skipped rather than failing, so the pure-unit tests
(base62) always run anywhere.
"""

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text

import app.database as db_mod
from app.config import get_settings
from app.database import Base, get_engine, get_redis, get_sessionmaker


@pytest_asyncio.fixture(autouse=True)
async def _bind_to_test_loop():
    """Rebind the shared engine/redis to the current test's event loop.

    pytest-asyncio (auto mode) gives each test its own event loop, but our app
    uses process-global engine/redis singletons. Null them before each test so
    they're lazily recreated on the running loop, and dispose them afterwards on
    that same loop to avoid cross-loop 'Event loop is closed' errors.
    """
    db_mod._engine = None
    db_mod._sessionmaker = None
    db_mod._redis = None
    yield
    try:
        await db_mod.close_connections()
    except Exception:  # noqa: BLE001
        pass


@pytest_asyncio.fixture
async def db(_bind_to_test_loop):
    """Ensure the schema exists and start each test with an empty links table."""
    engine = get_engine()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Postgres not available: {exc}")
    async with get_sessionmaker()() as session:
        await session.execute(text("TRUNCATE links RESTART IDENTITY"))
        await session.commit()
    yield


@pytest_asyncio.fixture
async def redis_client(_bind_to_test_loop):
    """A live Redis client, flushed before each test."""
    redis = get_redis()
    try:
        await redis.ping()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Redis not available: {exc}")
    await redis.flushdb()
    yield redis


@pytest_asyncio.fixture
async def client(db, redis_client):
    """HTTP client bound to the ASGI app with a live rate limiter configured."""
    from app.main import app
    from app.ratelimit.token_bucket import TokenBucket

    settings = get_settings()
    app.state.limiter = TokenBucket(
        redis=get_redis(),
        capacity=settings.rate_limit_capacity,
        refill_rate=settings.rate_limit_refill_per_sec,
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as ac:
        yield ac
