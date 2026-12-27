"""Де лишились файли скачаного, коли торент прибрано: щоб стрім чи нове скачування могли їх замінити.

Старі записи без шляху не замінюються: їх прибирає людина.

Revision ID: 0034
Revises: 0033
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "views",
        sa.Column("kept_path", sa.Text(), server_default="", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("views", "kept_path")
