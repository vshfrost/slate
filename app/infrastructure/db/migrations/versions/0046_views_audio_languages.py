"""Мови аудіо записів історії, перенесених зі старого агента; NULL — невідомо.

Revision ID: 0046
Revises: 0045
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "views", sa.Column("audio_languages", postgresql.JSONB(none_as_null=True))
    )


def downgrade() -> None:
    op.drop_column("views", "audio_languages")
