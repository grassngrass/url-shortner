"""create links table

Revision ID: 0001_create_links
Revises:
Create Date: 2026-07-12
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_create_links"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.schema.CreateSequence(sa.Sequence("links_id_seq")))
    op.create_table(
        "links",
        sa.Column(
            "id",
            sa.BigInteger(),
            server_default=sa.text("nextval('links_id_seq')"),
            nullable=False,
        ),
        sa.Column("short_code", sa.String(length=16), nullable=False),
        sa.Column("long_url", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "click_count",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("last_accessed", sa.DateTime(timezone=True), nullable=True),
        sa.Column("owner_ip", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_links_short_code"), "links", ["short_code"], unique=True
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_links_short_code"), table_name="links")
    op.drop_table("links")
    op.execute(sa.schema.DropSequence(sa.Sequence("links_id_seq")))
