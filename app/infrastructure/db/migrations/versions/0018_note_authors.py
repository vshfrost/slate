"""Хто додав переглянуте: нотатку пише лише ця людина.

Наявні записи `played` лишаються без автора, наявні `views` — без позначки серіалу.

Revision ID: 0018
Revises: 0017
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("played", sa.Column("added_by", sa.Uuid(), nullable=True))
    op.add_column(
        "views",
        sa.Column("series", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("views", "series")
    op.drop_column("played", "added_by")
