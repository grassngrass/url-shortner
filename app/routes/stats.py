"""GET /api/stats/{code} — click analytics for a short code."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models import Link
from app.schemas import StatsResponse

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/stats/{code}", response_model=StatsResponse)
async def stats(
    code: str,
    session: AsyncSession = Depends(get_session),
) -> StatsResponse:
    link = (
        await session.execute(select(Link).where(Link.short_code == code))
    ).scalar_one_or_none()
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Short link not found.")
    return StatsResponse(
        short_code=link.short_code,
        long_url=link.long_url,
        click_count=link.click_count,
        created_at=link.created_at,
        last_accessed=link.last_accessed,
        expires_at=link.expires_at,
    )
