"""Стан перевірки запису листа: коли остання завершилась і чому остання не вдалася.

`checked_at` порожній, доки запис не перевіряли; `check_error` порожній, коли остання перевірка вдалася.

Revision ID: 0040
Revises: 0039
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "waitlist", sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "waitlist",
        sa.Column("check_error", sa.Text(), server_default="", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("waitlist", "check_error")
    op.drop_column("waitlist", "checked_at")
