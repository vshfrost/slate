"""Події борди й їх доставка в зовнішній канал, канал додавання в журналі, порядок користувачів.

`views.channel` — NULL: у старих записів канал невідомий. `telegram_users.seq` — порядок, у якому людей додавали:
перший admin у базі — з найменшим `seq`.

Revision ID: 0023
Revises: 0022
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "board_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("seq", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("image", sa.Text(), nullable=True),
        sa.Column("buttons", JSONB(), server_default=sa.text("'[]'"), nullable=False),
        sa.Column("mention", sa.Uuid(), nullable=True),
        sa.Column("keyboard_button", sa.Text(), nullable=True),
        sa.Column("subject_kind", sa.String(16), nullable=True),
        sa.Column("subject_id", sa.String(64), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.UniqueConstraint("seq", name=op.f("uq_board_events_seq")),
    )
    op.create_index(op.f("ix_board_events_created_at"), "board_events", ["created_at"])
    op.create_table(
        "board_deliveries",
        sa.Column(
            "event_id",
            sa.Uuid(),
            sa.ForeignKey("board_events.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("channel", sa.String(16), primary_key=True),
        sa.Column("sent_id", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("views", sa.Column("channel", sa.String(16), nullable=True))
    op.add_column(
        "telegram_users",
        sa.Column("seq", sa.BigInteger(), sa.Identity(), nullable=False),
    )
    op.create_unique_constraint(
        op.f("uq_telegram_users_seq"), "telegram_users", ["seq"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("uq_telegram_users_seq"), "telegram_users", type_="unique")
    op.drop_column("telegram_users", "seq")
    op.drop_column("views", "channel")
    op.drop_table("board_deliveries")
    op.drop_index(op.f("ix_board_events_created_at"), table_name="board_events")
    op.drop_table("board_events")
