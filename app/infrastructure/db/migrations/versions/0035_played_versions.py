"""Перегляди за версіями: роздача, яку дивилися, і мітка, коли скачану версію замінили.

Наявні записи `played` дістають по одному перегляду з невідомою версією (`info_hash` порожній):
тоді slate ще не запам'ятовував, що саме дивилися. `views.retired_at` порожній: коли скачані версії
замінювали раніше, час не збережено.

Revision ID: 0035
Revises: 0034
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "views", sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "played_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "played_id",
            sa.Uuid(),
            sa.ForeignKey("played.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("episode", sa.Integer(), nullable=False),
        sa.Column("played_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("info_hash", sa.String(64), nullable=True),
        sa.Column("quality", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("downloaded", sa.Boolean(), nullable=True),
        sa.UniqueConstraint("played_id", "played_at", "episode"),
    )
    op.create_index("ix_played_versions_played_id", "played_versions", ["played_id"])
    op.execute(
        "INSERT INTO played_versions (id, played_id, episode, played_at) "
        "SELECT gen_random_uuid(), id, COALESCE(last_episode, 0), played_at FROM played"
    )


def downgrade() -> None:
    op.drop_index("ix_played_versions_played_id", table_name="played_versions")
    op.drop_table("played_versions")
    op.drop_column("views", "retired_at")
