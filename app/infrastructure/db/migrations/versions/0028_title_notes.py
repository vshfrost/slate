"""Одна нотатка на тайтл: старі нотатки записів «переглянуто» зливаються за тайтлом.

Тайтл — запис стіни борди: твір (`work:<id>`), а без твору — назва без регістру й розділових знаків
(`name:<назва>`); запис без твору, чия назва збігається з назвою твору, належить цьому твору. Нотатки одного
тайтла йдуть одна за одною, від старішого запису до новішого, через порожній рядок: нічого не губиться.
`played.note` лишається як є (відкат міграції повертає старий стан), але більше не читається.

Revision ID: 0028
Revises: 0027
"""

import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_APOSTROPHE = "ʼ"
_SEPARATOR = "\n\n"


def _plain(name: str) -> str:
    """Те саме, що `domain.viewing.authorship.plain_name`: міграція не залежить від коду застосунку."""
    text = unicodedata.normalize("NFC", name).casefold().replace(_APOSTROPHE, "")
    return "".join(c for c in text if c.isalnum())


def upgrade() -> None:
    op.create_table(
        "title_notes",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column(
            "revision", sa.Integer(), server_default=sa.text("1"), nullable=False
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_title_notes")),
    )
    bind = op.get_bind()
    works = bind.execute(sa.text("SELECT id, title, other_title FROM works")).all()
    known = {work.id for work in works}
    by_name: dict[str, object] = {}
    for work in works:
        for name in (work.title, work.other_title):
            if plain := _plain(name):
                by_name.setdefault(plain, work.id)
    rows = bind.execute(
        sa.text(
            "SELECT work_id, title, note FROM played WHERE btrim(note) <> '' "
            "ORDER BY played_at, id"
        )
    ).all()
    merged: dict[str, list[str]] = {}
    for row in rows:
        work_id = (
            row.work_id if row.work_id in known else by_name.get(_plain(row.title))
        )
        key = f"work:{work_id}" if work_id is not None else f"name:{_plain(row.title)}"
        merged.setdefault(key, []).append(row.note.strip())
    for key, notes in merged.items():
        bind.execute(
            sa.text("INSERT INTO title_notes (key, note) VALUES (:key, :note)"),
            {"key": key, "note": _SEPARATOR.join(notes)},
        )


def downgrade() -> None:
    op.drop_table("title_notes")
