"""GET /{code} — resolve a short code and 302-redirect to the long URL.

Implements cache-aside (Redis first, Postgres on miss, repopulate on the way
back) and records the click *asynchronously* so the redirect response is never
blocked on a database write.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

import redis.asyncio as aioredis

from app import cache
from app.database import get_redis, get_session, get_sessionmaker
from app.logging_config import get_logger
from app.models import Link

router = APIRouter(tags=["redirect"])
log = get_logger("routes.redirect")


async def _record_click(code: str) -> None:
    """Fire-and-forget click accounting on its own short-lived session.

    Runs after the response is sent (FastAPI BackgroundTask), so a slow/failed
    write can never delay or break a redirect.
    """
    sessionmaker = get_sessionmaker()
    try:
        async with sessionmaker() as session:
            await session.execute(
                update(Link)
                .where(Link.short_code == code)
                .values(
                    click_count=Link.click_count + 1,
                    last_accessed=datetime.now(timezone.utc),
                )
            )
            await session.commit()
    except Exception:  # pragma: no cover - best-effort, never surfaced to client
        log.warning("click_record_failed", short_code=code, exc_info=True)


@router.get("/{code}", include_in_schema=False)
async def redirect(
    code: str,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    redis: aioredis.Redis = Depends(get_redis),
) -> RedirectResponse:
    # 1) cache-aside read
    cached = await cache.get_cached(redis, code)
    if cached is not None:
        if cache.is_expired(cached.get("expires_at")):
            await cache.invalidate(redis, code)
            raise HTTPException(status.HTTP_410_GONE, "This link has expired.")
        background.add_task(_record_click, code)
        return RedirectResponse(cached["long_url"], status_code=status.HTTP_302_FOUND)

    # 2) miss -> authoritative read from Postgres
    link = (
        await session.execute(select(Link).where(Link.short_code == code))
    ).scalar_one_or_none()
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Short link not found.")

    if link.expires_at is not None and datetime.now(timezone.utc) >= link.expires_at:
        raise HTTPException(status.HTTP_410_GONE, "This link has expired.")

    # 3) repopulate cache on the way back, then redirect
    await cache.set_cached(redis, code, link.long_url, link.expires_at)
    background.add_task(_record_click, code)
    return RedirectResponse(link.long_url, status_code=status.HTTP_302_FOUND)
