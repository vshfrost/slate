"""Памʼять прочитаних доріжок: `release_files`.

Факти файлу роздачі (`file`) лежать за hash роздачі; стару таблицю не чіпаємо.

Revision ID: 0050
Revises: 0049
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "release_files",
        sa.Column("info_hash", sa.String(), primary_key=True),
        sa.Column("file", JSONB(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("release_files")
