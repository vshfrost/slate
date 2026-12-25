"""Лист очікування шукає за правилами пошуку: якість, про яку повідомляли, для кожної мови, і пошук, що йде зараз.

Revision ID: 0032
Revises: 0031
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "waitlist",
        sa.Column(
            "qualities",
            postgresql.JSONB(),
            server_default="{}",
            nullable=False,
        ),
    )
    op.add_column("waitlist", sa.Column("checking", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("waitlist", "checking")
    op.drop_column("waitlist", "qualities")
