"""Стеження за сезоном вмикається й вимикається, а журнал знає серії роздачі й чи її можна оновлювати.

`series_watches`: `enabled` — вимкнене стеження лишає посилання й дані, щоб увімкнути без пошуку;
`downloaded` — скачаний сезон (qBittorrent), а не стрім; `off_reason` — чому вимкнено без людини.
Наявні стеження лишаються ввімкненими стрімами.

`views`: сезон, скільки серій є й скільки має бути (NULL — невідомо), посилання на оновлення без apikey
і причина, чому оновити не можна (`magnet`, `own_torrent`). Старі записи їх не мають: за ними
стеження вручну не ввімкнути.

Revision ID: 0037
Revises: 0036
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "series_watches",
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "series_watches",
        sa.Column(
            "downloaded", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.add_column(
        "series_watches",
        sa.Column("off_reason", sa.Text(), server_default="", nullable=False),
    )
    op.add_column("views", sa.Column("series_season", sa.Integer(), nullable=True))
    op.add_column("views", sa.Column("series_have", sa.Integer(), nullable=True))
    op.add_column("views", sa.Column("series_total", sa.Integer(), nullable=True))
    op.add_column("views", sa.Column("update_url", sa.Text(), nullable=True))
    op.add_column("views", sa.Column("watch_block", sa.Text(), nullable=True))


def downgrade() -> None:
    for column in (
        "watch_block",
        "update_url",
        "series_total",
        "series_have",
        "series_season",
    ):
        op.drop_column("views", column)
    for column in ("off_reason", "downloaded", "enabled"):
        op.drop_column("series_watches", column)
