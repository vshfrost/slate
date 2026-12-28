"""Крапка для нових серій: оригінал зберігається за предметом і типом картинки (`Primary`, `Thumb`).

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
    op.add_column(
        "poster_dots",
        sa.Column("image", sa.String(16), nullable=False, server_default="Primary"),
    )
    op.drop_constraint("pk_poster_dots", "poster_dots", type_="primary")
    op.create_primary_key("pk_poster_dots", "poster_dots", ["item_id", "image"])


def downgrade() -> None:
    op.execute("DELETE FROM poster_dots WHERE image <> 'Primary'")
    op.drop_constraint("pk_poster_dots", "poster_dots", type_="primary")
    op.create_primary_key("pk_poster_dots", "poster_dots", ["item_id"])
    op.drop_column("poster_dots", "image")
