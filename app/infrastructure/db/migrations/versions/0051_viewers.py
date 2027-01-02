"""Акаунти: `viewers` і `viewer_id` у `played` та `played_versions`.

Міграція створює один акаунт «Спільний» і віддає йому всю наявну історію переглядів. Id акаунта відомий наперед
(`ON CONFLICT DO NOTHING`), тож повтор чи одночасний запуск другого не створить. Акаунт — це глядач, а не користувач
Telegram чи автор дії: `played.added_by` лишається як було.

Revision ID: 0051
Revises: 0050
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Збігається з `domain.identity.viewer`: міграція не залежить від коду, що може змінитися.
SHARED_ID = "a5e7ed00-0275-4000-8000-000000000001"
SHARED_NAME = "Спільний"


def upgrade() -> None:
    op.create_table(
        "viewers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.get_bind().execute(
        sa.text(
            "INSERT INTO viewers (id, name) VALUES (CAST(:id AS uuid), :name) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        {"id": SHARED_ID, "name": SHARED_NAME},
    )
    # Наявні рядки дістають спільний акаунт зі значення за замовчуванням.
    for table in ("played", "played_versions"):
        op.add_column(
            table,
            sa.Column(
                "viewer_id",
                sa.Uuid(),
                sa.ForeignKey("viewers.id"),
                nullable=False,
                server_default=sa.text(f"'{SHARED_ID}'"),
            ),
        )


def downgrade() -> None:
    op.drop_column("played_versions", "viewer_id")
    op.drop_column("played", "viewer_id")
    op.drop_table("viewers")
