"""Стан серіалу: чи ще виходить (твір) і id TMDB запису стеження.

Revision ID: 0030
Revises: 0029
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("works", sa.Column("running", sa.Boolean(), nullable=True))
    op.add_column("series_watches", sa.Column("tmdb_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("series_watches", "tmdb_id")
    op.drop_column("works", "running")
