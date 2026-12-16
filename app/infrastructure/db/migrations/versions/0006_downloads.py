"""Позначка «скачано» й розмір скачування в історії.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "views",
        sa.Column(
            "downloaded", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.add_column(
        "views",
        sa.Column("size", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("views", "size")
    op.drop_column("views", "downloaded")
