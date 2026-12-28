"""Крапка «нове» на постері в Jellyfin: оригінали постерів і момент, відколи крапки ставляться.

Момент записує перша звірка: тайтли, додані до неї, крапок не отримують.

Revision ID: 0043
Revises: 0042
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "poster_dots",
        sa.Column("item_id", sa.Text(), primary_key=True),
        sa.Column("original", sa.LargeBinary(), nullable=False),
        sa.Column("original_type", sa.String(64), nullable=False),
        sa.Column("dotted_sha", sa.String(64), nullable=False),
        sa.Column("dotted_tag", sa.Text(), nullable=True),
    )
    op.create_table(
        "poster_dot_start",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_poster_dot_start_single"),
    )


def downgrade() -> None:
    op.drop_table("poster_dot_start")
    op.drop_table("poster_dots")
