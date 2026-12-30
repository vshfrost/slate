"""Картка пошуку для Telegram у подіях борди; NULL — подія без картки.

Revision ID: 0047
Revises: 0046
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "board_events", sa.Column("card", postgresql.JSONB(none_as_null=True))
    )


def downgrade() -> None:
    op.drop_column("board_events", "card")
