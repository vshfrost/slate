"""Історія переглянутого й журнал замірів швидкості: views, speed_samples.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "views",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("quality", sa.Text(), nullable=False),
        sa.Column("tracker", sa.Text(), nullable=False),
        sa.Column("info_hash", sa.String(length=64), nullable=False),
        sa.Column("watched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_views")),
    )
    op.create_index(op.f("ix_views_user_id"), "views", ["user_id"])
    op.create_index(op.f("ix_views_watched_at"), "views", ["watched_at"])
    op.create_table(
        "speed_samples",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tracker", sa.Text(), nullable=False),
        sa.Column("seeders", sa.Integer(), nullable=True),
        sa.Column("leechers", sa.Integer(), nullable=True),
        sa.Column("mbps", sa.Float(), nullable=False),
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_speed_samples")),
    )
    op.create_index(op.f("ix_speed_samples_tracker"), "speed_samples", ["tracker"])


def downgrade() -> None:
    op.drop_index(op.f("ix_speed_samples_tracker"), table_name="speed_samples")
    op.drop_table("speed_samples")
    op.drop_index(op.f("ix_views_watched_at"), table_name="views")
    op.drop_index(op.f("ix_views_user_id"), table_name="views")
    op.drop_table("views")
