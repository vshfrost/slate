"""Умови очікування кожного запису листа: роздільність, діапазон, джерело, мови, автододавання, версія правки.

Наявні записи беруть умови з налаштувань на мить міграції (мови, найнижча якість, екранки; нема ключа — типове
значення), автододавання в них вимкнене. Пізніші зміни налаштувань умов записів не міняють.
`version` — лічильник правок для перевірки одночасних змін.

Revision ID: 0039
Revises: 0038
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RESOLUTIONS = ["720p", "1080p", "4K"]
_RANGES = ["SDR", "HDR", "Dolby Vision"]
_SOURCES = ["cam", "web-dl", "bluray", "remux"]


def _conditions(stored: dict[str, object]) -> dict[str, object]:
    languages = stored.get("languages", ["uk", "ru"])
    quality = stored.get("min_quality", "1080p")
    screeners = stored.get("screeners", False)
    return {
        "resolutions": _RESOLUTIONS[_RESOLUTIONS.index(str(quality)) :],
        "ranges": _RANGES,
        "sources": _SOURCES if screeners is True else _SOURCES[1:],
        "languages": languages,
        "auto_add": False,
    }


def upgrade() -> None:
    op.add_column("waitlist", sa.Column("conditions", JSONB(), nullable=True))
    op.add_column(
        "waitlist",
        sa.Column("version", sa.Integer(), server_default="0", nullable=False),
    )
    bind = op.get_bind()
    stored: dict[str, object] = {
        row[0]: row[1]
        for row in bind.execute(sa.text("SELECT key, value FROM settings"))
    }
    bind.execute(
        sa.text("UPDATE waitlist SET conditions = CAST(:conditions AS jsonb)"),
        {"conditions": json.dumps(_conditions(stored))},
    )
    op.alter_column("waitlist", "conditions", nullable=False)


def downgrade() -> None:
    op.drop_column("waitlist", "version")
    op.drop_column("waitlist", "conditions")
