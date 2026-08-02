"""FastAPI application factory and entrypoint.

Stage 1: wires configuration, structured logging, lifespan management, a health
check, and static frontend serving. Feature routers (shorten, redirect, stats)
are mounted in later stages.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import close_connections, get_redis
from app.logging_config import configure_logging, get_logger
from app.ratelimit.token_bucket import TokenBucket
from app.routes import redirect, shorten, stats

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    log = get_logger("app")
    settings = get_settings()
    # Build the shared rate limiter once and hang it on app.state so the
    # dependency can reach it without re-registering the Lua script per request.
    app.state.limiter = TokenBucket(
        redis=get_redis(),
        capacity=settings.rate_limit_capacity,
        refill_rate=settings.rate_limit_refill_per_sec,
    )
    log.info(
        "startup",
        app_env=settings.app_env,
        base_url=settings.base_url,
        rl_capacity=settings.rate_limit_capacity,
        rl_refill=settings.rate_limit_refill_per_sec,
    )
    try:
        yield
    finally:
        await close_connections()
        log.info("shutdown")


def create_app() -> FastAPI:
    app = FastAPI(
        title="URL Shortener",
        version="0.1.0",
        description="Production-style URL shortener with a custom Redis token-bucket rate limiter.",
        lifespan=lifespan,
    )

    @app.get("/health", tags=["meta"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    # API routers (specific paths) first.
    app.include_router(shorten.router)
    app.include_router(stats.router)

    # Static frontend. Mounted before the catch-all so it isn't shadowed.
    if FRONTEND_DIR.is_dir():
        @app.get("/", include_in_schema=False)
        async def index() -> FileResponse:
            return FileResponse(FRONTEND_DIR / "index.html")

        app.mount(
            "/static",
            StaticFiles(directory=FRONTEND_DIR),
            name="static",
        )

    # Redirect catch-all "/{code}" registered LAST so it never shadows
    # /health, /api/*, /docs, /openapi.json, or /static.
    app.include_router(redirect.router)

    return app


app = create_app()
