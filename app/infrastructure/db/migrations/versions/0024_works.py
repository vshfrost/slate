"""Твори журналу: додавання й записи «переглянуто» належать твору.

Наявні записи `views` і `played` лишаються без змін, `work_id` у них порожній.

Revision ID: 0024
Revises: 0023
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "works",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column(
            "other_title", sa.Text(), server_default=sa.text("''"), nullable=False
        ),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("tmdb_id", sa.Integer(), nullable=True),
        sa.Column("imdb_id", sa.Text(), nullable=True),
        sa.Column("overview", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("poster_url", sa.Text(), nullable=True),
        sa.Column("poster", sa.LargeBinary(), nullable=True),
        sa.Column("poster_small", sa.LargeBinary(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_works")),
        sa.UniqueConstraint("kind", "tmdb_id", name=op.f("uq_works_kind")),
    )
    for table in ("views", "played"):
        op.add_column(table, sa.Column("work_id", sa.Uuid(), nullable=True))
        op.create_index(op.f(f"ix_{table}_work_id"), table, ["work_id"])
        op.create_foreign_key(
            op.f(f"fk_{table}_work_id_works"),
            table,
            "works",
            ["work_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    for table in ("played", "views"):
        op.drop_constraint(op.f(f"fk_{table}_work_id_works"), table, type_="foreignkey")
        op.drop_index(op.f(f"ix_{table}_work_id"), table_name=table)
        op.drop_column(table, "work_id")
    op.drop_table("works")
