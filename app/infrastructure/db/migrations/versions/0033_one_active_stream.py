"""Одна активна роздача фільму чи сезону: сезон стріму, мітка заміни, прибирання торента.

Наявні дані: для кожного твору й сезону активний найновіший стрім — на нього ведуть `.strm`
(кожен стрім перезаписує їх). Попередні стріми того самого твору й сезону позначаються замінені;
скачування, записи без твору й чужі сезони не чіпаються. Торенти замінених не прибираються.

Revision ID: 0033
Revises: 0032
"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Той самий розбір сезону, що в `domain.releases.seasons`: міграція не залежить від коду застосунку.
_SEASON = re.compile(
    r"(?:\bS(\d{1,2})(?!\d)|(?:сезон\w*|season)\s*(\d{1,2}))", re.IGNORECASE
)


def _season(title: str) -> int:
    found = _SEASON.search(title)
    return int(found[1] or found[2]) if found else 1


def upgrade() -> None:
    op.add_column("views", sa.Column("season", sa.Integer(), nullable=True))
    op.add_column(
        "views",
        sa.Column("replaced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "views",
        sa.Column(
            "cleanup_pending",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    conn = op.get_bind()
    streams = conn.execute(
        sa.text(
            "SELECT id, work_id, title, series, watched_at FROM views "
            "WHERE NOT downloaded ORDER BY watched_at, id"
        )
    ).all()
    seasons = {row.id: _season(row.title) for row in streams if row.series}
    for view_id, season in seasons.items():
        conn.execute(
            sa.text("UPDATE views SET season = :season WHERE id = :id"),
            {"season": season, "id": view_id},
        )
    newest: dict[tuple[object, int | None], object] = {}
    for row in streams:
        if row.work_id is None:
            continue
        key = (row.work_id, seasons.get(row.id))
        if key in newest:
            conn.execute(
                sa.text("UPDATE views SET replaced_at = :at WHERE id = :id"),
                {"at": row.watched_at, "id": newest[key]},
            )
        newest[key] = row.id


def downgrade() -> None:
    op.drop_column("views", "cleanup_pending")
    op.drop_column("views", "replaced_at")
    op.drop_column("views", "season")
