"""Застарілий серіал: питання «що робити» замість видалення.

`series_watches.question_id` — id питання про застарілу роздачу (NULL — не питали), `answered` — відповіли
«Знайти іншу роздачу»: питання закрите, а позначка ❗ лишається. Записи, що вже стояли з ❗, питання ще не мають:
перша перевірка поставить його один раз, роздачу вона не видаляє.

Revision ID: 0038
Revises: 0037
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("series_watches", sa.Column("question_id", sa.Uuid(), nullable=True))
    op.add_column(
        "series_watches",
        sa.Column("answered", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("series_watches", "answered")
    op.drop_column("series_watches", "question_id")
