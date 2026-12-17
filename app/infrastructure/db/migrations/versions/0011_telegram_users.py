"""Прив'язка до Telegram переїжджає з users у telegram_users разом з імʼям із чату.

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "telegram_users",
        sa.Column("chat_user_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "name", sa.String(length=64), server_default=sa.text("''"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_telegram_users_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("chat_user_id", name=op.f("pk_telegram_users")),
        sa.UniqueConstraint("user_id", name=op.f("uq_telegram_users_user_id")),
    )
    op.execute(
        "INSERT INTO telegram_users (chat_user_id, user_id, name) "
        "SELECT chat_user_id, id, name FROM users"
    )
    # Унікальність chat_user_id зникає разом з колонкою.
    op.drop_column("users", "chat_user_id")
    op.drop_column("users", "name")


def downgrade() -> None:
    op.add_column("users", sa.Column("chat_user_id", sa.String(length=64)))
    op.add_column(
        "users",
        sa.Column(
            "name", sa.String(length=64), server_default=sa.text("''"), nullable=False
        ),
    )
    op.execute(
        "UPDATE users SET chat_user_id = t.chat_user_id, name = t.name "
        "FROM telegram_users t WHERE t.user_id = users.id"
    )
    # Користувач без прив'язки в старій схемі неможливий: тоді відкат зупиниться тут.
    op.alter_column("users", "chat_user_id", nullable=False)
    op.create_unique_constraint(
        op.f("uq_users_chat_user_id"), "users", ["chat_user_id"]
    )
    op.drop_table("telegram_users")
