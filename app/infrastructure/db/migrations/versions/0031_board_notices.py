"""Сповіщення борди: вид події в дзвіночку й час, коли її прочитано.

Revision ID: 0031
Revises: 0030
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("board_events", sa.Column("notice", sa.String(16), nullable=True))
    op.add_column(
        "board_events", sa.Column("read_at", sa.DateTime(timezone=True), nullable=True)
    )
    # Дзвіночок читає лише сповіщення, найновіші першими.
    op.create_index(
        "ix_board_events_notice_created",
        "board_events",
        ["created_at"],
        postgresql_where=sa.text("notice IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_board_events_notice_created", table_name="board_events")
    op.drop_column("board_events", "read_at")
    op.drop_column("board_events", "notice")
