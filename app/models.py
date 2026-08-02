"""ORM models."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Sequence, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

# Explicit sequence so we can pull an id (nextval) *before* insert when we need
# to compute a base62 code from it, and so the sequence name is deterministic
# across the ORM model and the Alembic migration.
link_id_seq = Sequence("links_id_seq")


class Link(Base):
    __tablename__ = "links"

    id: Mapped[int] = mapped_column(
        BigInteger,
        link_id_seq,
        primary_key=True,
        server_default=link_id_seq.next_value(),
    )
    # Unique + indexed: this is the redirect lookup key and must be collision-free.
    short_code: Mapped[str] = mapped_column(
        String(16), unique=True, index=True, nullable=False
    )
    long_url: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    click_count: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default="0", default=0
    )
    last_accessed: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    owner_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return f"<Link {self.short_code} -> {self.long_url[:40]!r}>"
