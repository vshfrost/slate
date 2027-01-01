"""Дані події про серії (сезон, номери, версія, постер) у подіях борди; NULL — подія без них.

Revision ID: 0048
Revises: 0047
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "board_events", sa.Column("details", postgresql.JSONB(none_as_null=True))
    )


def downgrade() -> None:
    op.drop_column("board_events", "details")
