"""Лист очікування на борді: постер запису й пам'ять про те, що твір додано з листа.

Revision ID: 0029
Revises: 0028
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("waitlist", sa.Column("poster", sa.Text(), nullable=True))
    op.create_table(
        "waitlist_added",
        sa.Column("kind", sa.String(length=5), nullable=False),
        sa.Column("tmdb_id", sa.Integer(), nullable=False),
        sa.Column(
            "added_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("kind", "tmdb_id", name=op.f("pk_waitlist_added")),
    )


def downgrade() -> None:
    op.drop_table("waitlist_added")
    op.drop_column("waitlist", "poster")
