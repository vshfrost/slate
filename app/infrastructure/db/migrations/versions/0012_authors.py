"""Автор пошуку й запису листа очікування; у старих рядків — NULL.

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("searches", sa.Column("user_id", sa.Uuid(), nullable=True))
    op.add_column("waitlist", sa.Column("user_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("waitlist", "user_id")
    op.drop_column("searches", "user_id")
