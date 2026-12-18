"""Нотатка до запису історії переглянутого з Jellyfin; старі `views` переносяться в `played` один раз.

Запис `views` стає записом `played` з тим самим id (щоб чекана нотатка далі влучала) і ключем
`view|<id>`: повторний перенос дублів не дає. `views` не змінюється.

Revision ID: 0016
Revises: 0015
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "played",
        sa.Column("note", sa.Text(), server_default=sa.text("''"), nullable=False),
    )
    op.execute(
        "INSERT INTO played (id, key, kind, title, year, season, last_episode, played_at, note) "
        "SELECT id, 'view|' || id::text, 'movie', title, NULL, NULL, NULL, watched_at, note "
        "FROM views ON CONFLICT (key) DO NOTHING"
    )


def downgrade() -> None:
    op.execute("DELETE FROM played WHERE key LIKE 'view|%'")
    op.drop_column("played", "note")
