"""Нотатки до переглядів, імена з чату й очікування нотатки.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "name", sa.String(length=64), server_default=sa.text("''"), nullable=False
        ),
    )
    op.add_column(
        "views",
        sa.Column("note", sa.Text(), server_default=sa.text("''"), nullable=False),
    )
    op.create_table(
        "note_prompts",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("view_id", sa.Uuid(), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_note_prompts")),
    )


def downgrade() -> None:
    op.drop_table("note_prompts")
    op.drop_column("views", "note")
    op.drop_column("users", "name")
