"""Автододавання запису листа: що додається чи додано, чому не вдалося й роздачі, яких автоматично більше не беруть.

Revision ID: 0041
Revises: 0040
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "waitlist", sa.Column("auto", JSONB(none_as_null=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("waitlist", "auto")
