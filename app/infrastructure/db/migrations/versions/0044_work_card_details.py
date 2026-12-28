"""Дані картки твору з каталогу: жанри, тривалість фільму, кількість сезонів і коли їх питали.

NULL — невідомо чи ще не питали (`card_details_at` каже, чи питали).

Revision ID: 0044
Revises: 0043
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("works", sa.Column("genres", sa.JSON(none_as_null=True)))
    op.add_column("works", sa.Column("runtime_min", sa.Integer()))
    op.add_column("works", sa.Column("seasons", sa.Integer()))
    op.add_column("works", sa.Column("card_details_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("works", "card_details_at")
    op.drop_column("works", "seasons")
    op.drop_column("works", "runtime_min")
    op.drop_column("works", "genres")
