"""Запитання про нотатку памʼятає, до якого воно запису.

Revision ID: 0020
Revises: 0019
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("questions", sa.Column("view_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    # Без колонки запитання про нотатку виглядали б як «Що шукати?».
    op.execute("DELETE FROM questions WHERE view_id IS NOT NULL")
    op.drop_column("questions", "view_id")
