"""Нотатки тайтлів на AsyncSession того ж unit of work."""

from collections.abc import Sequence

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.notes import TitleNote
from infrastructure.db.notes.tables import TitleNoteRow

SEPARATOR = "\n\n"


class SqlAlchemyNotesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, key: str) -> TitleNote:
        row = await self._session.get(TitleNoteRow, key)
        return TitleNote() if row is None else TitleNote(row.note, row.revision)

    async def all(self) -> dict[str, str]:
        rows = await self._session.execute(
            select(TitleNoteRow.key, TitleNoteRow.note).where(TitleNoteRow.note != "")
        )
        return dict(rows.all())

    async def put(
        self, key: str, text: str, *, revision: int | None
    ) -> TitleNote | None:
        created = insert(TitleNoteRow).values(key=key, note=text, revision=1)
        if revision is None:
            statement = created.on_conflict_do_update(
                index_elements=[TitleNoteRow.key],
                set_={
                    "note": text,
                    "revision": TitleNoteRow.revision + 1,
                    "updated_at": func.now(),
                },
            )
        elif revision == 0:
            statement = created.on_conflict_do_nothing(
                index_elements=[TitleNoteRow.key]
            )
        else:
            statement = None
        if statement is not None:
            row = (
                await self._session.execute(
                    statement.returning(TitleNoteRow.note, TitleNoteRow.revision)
                )
            ).first()
        else:
            # Той, хто бачив ревізію N, пише лише поверх неї: умова в самому UPDATE, без гонки.
            row = (
                await self._session.execute(
                    update(TitleNoteRow)
                    .where(TitleNoteRow.key == key, TitleNoteRow.revision == revision)
                    .values(
                        note=text,
                        revision=TitleNoteRow.revision + 1,
                        updated_at=func.now(),
                    )
                    .returning(TitleNoteRow.note, TitleNoteRow.revision)
                )
            ).first()
        return None if row is None else TitleNote(row[0], row[1])

    async def fold(self, keys: Sequence[str], into: str) -> None:
        wanted = [*dict.fromkeys(keys), into]
        rows = (
            await self._session.scalars(
                select(TitleNoteRow)
                .where(TitleNoteRow.key.in_(wanted))
                .order_by(TitleNoteRow.updated_at, TitleNoteRow.key)
                .with_for_update()
            )
        ).all()
        others = [row for row in rows if row.key != into]
        if not others:
            return
        texts = [row.note for row in rows if row.note]
        target = next((row for row in rows if row.key == into), None)
        await self._session.execute(
            delete(TitleNoteRow).where(TitleNoteRow.key.in_([r.key for r in others]))
        )
        if target is None:
            self._session.add(
                TitleNoteRow(key=into, note=SEPARATOR.join(texts), revision=1)
            )
        else:
            target.note = SEPARATOR.join(texts)
            target.revision += 1
            target.updated_at = func.now()
        await self._session.flush()
