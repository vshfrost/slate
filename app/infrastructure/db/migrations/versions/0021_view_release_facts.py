"""Журнал `views` зберігає дані роздачі й файлу.

Наявні записи лишаються з NULL: «невідомо».

Revision ID: 0021
Revises: 0020
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("views", sa.Column("original_title", sa.Text(), nullable=True))
    op.add_column("views", sa.Column("release_size", sa.BigInteger(), nullable=True))
    op.add_column("views", sa.Column("seeders", sa.Integer(), nullable=True))
    op.add_column("views", sa.Column("leechers", sa.Integer(), nullable=True))
    op.add_column("views", sa.Column("advice", sa.Text(), nullable=True))
    op.add_column("views", sa.Column("check_verdict", sa.Text(), nullable=True))
    op.add_column("views", sa.Column("file", JSONB(), nullable=True))


def downgrade() -> None:
    for column in (
        "file",
        "check_verdict",
        "advice",
        "leechers",
        "seeders",
        "release_size",
        "original_title",
    ):
        op.drop_column("views", column)
