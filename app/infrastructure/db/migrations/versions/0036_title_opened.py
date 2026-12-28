"""Коли картку тайтла відкрили: стан «ще не відкрито» на стіні.

Наявні записи журналу дістають час міграції: до оновлення slate не знав, що відкрито, тож жоден
тайтл не стає «новим» заднім числом. Нові записи мають NULL, доки картку не відкриють.

Revision ID: 0036
Revises: 0035
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "views", sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute("UPDATE views SET opened_at = now()")


def downgrade() -> None:
    op.drop_column("views", "opened_at")
