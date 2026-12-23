"""Файли `.torrent`, які людина дала slate: вміст до вибору, не довше 15 хв.

Revision ID: 0025
Revises: 0024
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "torrent_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_torrent_files")),
    )
    op.create_index(
        op.f("ix_torrent_files_created_at"), "torrent_files", ["created_at"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_torrent_files_created_at"), table_name="torrent_files")
    op.drop_table("torrent_files")
