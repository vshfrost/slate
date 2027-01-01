"""Довідник жанрів (`genres`) і звʼязки творів з жанрами (`work_genres`).

Жанри з `works.genres` переносяться зведеними назвами, дублі в списку зливаються. Стара колонка лишається (її
прибирає окрема задача).

Revision ID: 0049
Revises: 0048
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from domain.works.genres import exact_genre

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "genres",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
    )
    op.create_index(
        "genres_name_lower_key", "genres", [sa.text("lower(name)")], unique=True
    )
    op.create_table(
        "work_genres",
        sa.Column(
            "work_id",
            sa.Uuid(),
            sa.ForeignKey("works.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "genre_id",
            sa.Integer(),
            sa.ForeignKey("genres.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    _carry_over()


def _carry_over() -> None:
    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, genres FROM works WHERE genres IS NOT NULL")
    ).all()
    linked: dict[object, dict[str, str]] = {}
    for work_id, names in rows:
        exact = (exact_genre(name) for name in names if isinstance(name, str))
        linked[work_id] = {name.lower(): name for name in exact if name is not None}
    catalog: dict[str, str] = {}
    for genres in linked.values():
        catalog.update(
            {key: name for key, name in genres.items() if key not in catalog}
        )
    ids: dict[str, int] = {}
    for key in sorted(catalog):
        ids[key] = conn.execute(
            sa.text("INSERT INTO genres (name) VALUES (:name) RETURNING id"),
            {"name": catalog[key]},
        ).scalar_one()
    for work_id, genres in linked.items():
        for key in genres:
            conn.execute(
                sa.text(
                    "INSERT INTO work_genres (work_id, genre_id) VALUES (:work, :genre)"
                ),
                {"work": work_id, "genre": ids[key]},
            )


def downgrade() -> None:
    op.drop_table("work_genres")
    op.drop_index("genres_name_lower_key", table_name="genres")
    op.drop_table("genres")
