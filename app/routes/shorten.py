"""POST /api/shorten — create a short link."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_session
from app.logging_config import get_logger
from app.models import Link
from app.ratelimit.dependency import rate_limit
from app.schemas import ShortenRequest, ShortenResponse
from app.shortcode import code_for_id
from app.validation import validate_alias, validate_long_url

router = APIRouter(prefix="/api", tags=["shorten"])
log = get_logger("routes.shorten")


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _short_url(code: str) -> str:
    return f"{get_settings().base_url.rstrip('/')}/{code}"


@router.post(
    "/shorten",
    response_model=ShortenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit)],
)
async def shorten(
    payload: ShortenRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> ShortenResponse:
    # --- validate input -> 400 -----------------------------------------
    try:
        long_url = validate_long_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    alias: str | None = None
    if payload.custom_alias is not None:
        try:
            alias = validate_alias(payload.custom_alias)
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    expires_at: datetime | None = None
    if payload.expires_in_seconds is not None:
        expires_at = datetime.now(timezone.utc) + timedelta(
            seconds=payload.expires_in_seconds
        )

    owner_ip = _client_ip(request)

    # --- custom alias: rely on the UNIQUE constraint for correctness ----
    # We do NOT "check then insert" (that has a TOCTOU race under concurrency).
    # We insert and let Postgres' unique index arbitrate; a loser gets 409.
    if alias is not None:
        link = Link(
            short_code=alias,
            long_url=long_url,
            expires_at=expires_at,
            owner_ip=owner_ip,
        )
        session.add(link)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Alias '{alias}' is already taken.",
            )
        await session.refresh(link)
        log.info("created", short_code=link.short_code, alias=True, ip=owner_ip)
        return _to_response(link)

    # --- auto code: pull the next id, derive a collision-free base62 code
    seq_val = (
        await session.execute(text("SELECT nextval('links_id_seq')"))
    ).scalar_one()
    code = code_for_id(seq_val)
    link = Link(
        id=seq_val,
        short_code=code,
        long_url=long_url,
        expires_at=expires_at,
        owner_ip=owner_ip,
    )
    session.add(link)
    await session.commit()
    await session.refresh(link)
    log.info("created", short_code=link.short_code, alias=False, ip=owner_ip)
    return _to_response(link)


def _to_response(link: Link) -> ShortenResponse:
    return ShortenResponse(
        short_code=link.short_code,
        short_url=_short_url(link.short_code),
        long_url=link.long_url,
        created_at=link.created_at,
        expires_at=link.expires_at,
    )
