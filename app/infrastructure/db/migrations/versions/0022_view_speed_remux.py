"""Журнал `views` зберігає швидкість, тривалість скачування й результат ремуксу.

Наявні записи лишаються з NULL: «невідомо».

Revision ID: 0022
Revises: 0021
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("views", sa.Column("peak_mbps", sa.Float(), nullable=True))
    op.add_column("views", sa.Column("average_mbps", sa.Float(), nullable=True))
    op.add_column("views", sa.Column("download_seconds", sa.Float(), nullable=True))
    op.add_column("views", sa.Column("download_complete", sa.Boolean(), nullable=True))
    op.add_column("views", sa.Column("remux_result", sa.Text(), nullable=True))


def downgrade() -> None:
    for column in (
        "remux_result",
        "download_complete",
        "download_seconds",
        "average_mbps",
        "peak_mbps",
    ):
        op.drop_column("views", column)
