"""Лист очікування на AsyncSession того ж unit of work."""

from dataclasses import asdict
from datetime import datetime
from typing import Any, Literal, cast
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.searches import SearchRecord, SearchRow
from application.ports.waitlist import Auto, Offer, WaitEntry
from domain.identity.ids import UserId
from domain.waitlist.conditions import Conditions
from infrastructure.db.search.codec import RecordHead, record_data, restore_record
from infrastructure.db.waitlist.tables import WaitlistAddedRow, WaitlistRow


class SqlAlchemyWaitlistRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, entry: WaitEntry) -> bool:
        added = await self._session.execute(
            insert(WaitlistRow)
            .values(
                id=entry.id,
                kind=entry.kind,
                tmdb_id=entry.tmdb_id,
                season=entry.season,
                ua=entry.ua,
                en=entry.en,
                year=entry.year,
                added_at=entry.added_at,
                notified=_notified(entry),
                qualities=_qualities(entry),
                checking=entry.checking,
                offer=_offer(entry),
                user_id=None if entry.user_id is None else entry.user_id.value,
                poster=entry.poster,
                conditions=_conditions_json(entry.conditions),
                version=entry.version,
                checked_at=entry.checked_at,
                check_error=entry.check_error,
                auto=_auto(entry),
            )
            .on_conflict_do_nothing()
            .returning(WaitlistRow.id)
        )
        return added.first() is not None

    async def get(
        self, entry_id: UUID, *, for_update: bool = False
    ) -> WaitEntry | None:
        row = await self._session.get(
            WaitlistRow, entry_id, with_for_update=for_update or None
        )
        return None if row is None else _entry(row)

    async def all(self) -> list[WaitEntry]:
        rows = await self._session.scalars(
            select(WaitlistRow).order_by(WaitlistRow.added_at, WaitlistRow.id)
        )
        return [_entry(row) for row in rows]

    async def save(self, entry: WaitEntry) -> None:
        await self._session.execute(
            update(WaitlistRow)
            .where(WaitlistRow.id == entry.id)
            .values(
                qualities=_qualities(entry),
                checking=entry.checking,
                offer=_offer(entry),
                checked_at=entry.checked_at,
                check_error=entry.check_error,
                auto=_auto(entry),
            )
        )

    async def change(self, entry: WaitEntry) -> None:
        await self._session.execute(
            update(WaitlistRow)
            .where(WaitlistRow.id == entry.id)
            .values(
                conditions=_conditions_json(entry.conditions),
                version=entry.version,
                season=entry.season,
                qualities=_qualities(entry),
                checking=entry.checking,
                offer=_offer(entry),
                checked_at=entry.checked_at,
                check_error=entry.check_error,
                auto=_auto(entry),
            )
        )

    async def remove(self, entry_id: UUID) -> None:
        await self._session.execute(
            delete(WaitlistRow).where(WaitlistRow.id == entry_id)
        )

    async def mark_added(self, entry: WaitEntry) -> None:
        await self._session.execute(
            insert(WaitlistAddedRow)
            .values(kind=entry.kind, tmdb_id=entry.tmdb_id)
            .on_conflict_do_nothing()
        )


def _conditions_json(conditions: Conditions) -> dict[str, Any]:
    return {
        "resolutions": list(conditions.resolutions),
        "ranges": list(conditions.ranges),
        "sources": list(conditions.sources),
        "languages": list(conditions.languages),
        "auto_add": conditions.auto_add,
    }


def _conditions(data: dict[str, Any]) -> Conditions:
    return Conditions(
        resolutions=tuple(data["resolutions"]),
        ranges=tuple(data["ranges"]),
        sources=tuple(data["sources"]),
        languages=tuple(data["languages"]),
        auto_add=bool(data["auto_add"]),
    )


def _notified(entry: WaitEntry) -> list[int] | None:
    return None if entry.notified is None else list(entry.notified)


def _qualities(entry: WaitEntry) -> dict[str, list[int]]:
    return {language: list(key) for language, key in entry.qualities.items()}


def _auto(entry: WaitEntry) -> dict[str, Any] | None:
    auto = entry.auto
    if auto is None:
        return None
    return {
        "state": auto.state,
        "method": auto.method,
        "quality": auto.quality,
        "others": auto.others,
        "error": auto.error,
        "refused": list(auto.refused),
        "replaces": list(auto.replaces),
        "unseen": auto.unseen,
        "no_space": auto.no_space,
    }


def _restored_auto(data: dict[str, Any] | None) -> Auto | None:
    if data is None:
        return None
    return Auto(
        state=data["state"],
        method=data["method"],
        quality=data["quality"],
        others=data["others"],
        error=data["error"],
        refused=tuple(data["refused"]),
        replaces=tuple(data.get("replaces", ())),
        unseen=int(data.get("unseen", 0)),
        no_space=str(data.get("no_space", "")),
    )


def _offer(entry: WaitEntry) -> dict[str, object] | None:
    if entry.offer is None:
        return None
    record = entry.offer.record
    return {
        "id": entry.offer.id.hex,
        "kept": entry.offer.kept,
        "rows": [asdict(row) for row in entry.offer.rows],
        "record": None if record is None else _record(record),
    }


def _record(record: SearchRecord) -> dict[str, object]:
    return {
        "id": record.id.hex,
        "query": record.query,
        "created_at": record.created_at.isoformat(),
        "message_id": record.message_id,
        "user_id": None if record.user_id is None else str(record.user_id.value),
        "data": record_data(record),
    }


def _restored(data: dict[str, Any] | None) -> SearchRecord | None:
    if data is None:
        return None
    head = RecordHead(
        id=UUID(hex=data["id"]),
        query=data["query"],
        created_at=datetime.fromisoformat(data["created_at"]),
        message_id=data["message_id"],
        user_id=None if data["user_id"] is None else UUID(data["user_id"]),
    )
    return restore_record(head, data["data"])


def _entry(row: WaitlistRow) -> WaitEntry:
    offer = row.offer
    return WaitEntry(
        id=row.id,
        kind=cast(Literal["movie", "tv"], row.kind),
        tmdb_id=row.tmdb_id,
        season=row.season,
        ua=row.ua,
        en=row.en,
        year=row.year,
        added_at=row.added_at,
        user_id=None if row.user_id is None else UserId(row.user_id),
        poster=row.poster,
        conditions=_conditions(row.conditions),
        version=row.version,
        checked_at=row.checked_at,
        check_error=row.check_error,
        auto=_restored_auto(row.auto),
        notified=None if row.notified is None else tuple(row.notified),
        qualities={
            language: tuple(key) for language, key in (row.qualities or {}).items()
        },
        checking=row.checking,
        offer=None
        if offer is None
        else Offer(
            id=UUID(hex=offer["id"]),
            kept=bool(offer.get("kept", False)),
            rows=tuple(SearchRow.restore(item) for item in offer["rows"]),
            record=_restored(offer.get("record")),
        ),
    )
