"""Сховище файлів `.torrent` на AsyncSession того ж unit of work."""

from dataclasses import asdict
from typing import Any
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.media import TitleMatch
from application.ports.torrent_files import (
    KEEP_RECORD,
    Choice,
    Stage,
    TorrentFileRecord,
)
from domain.identity.ids import UserId
from domain.releases.file_facts import facts_from_json, facts_to_json
from domain.releases.library import TorrentFile
from infrastructure.db.torrent_files.tables import TorrentFileRow


class SqlAlchemyTorrentFileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, record: TorrentFileRecord) -> None:
        await self._session.execute(
            delete(TorrentFileRow).where(
                TorrentFileRow.created_at <= record.created_at - KEEP_RECORD
            )
        )
        await self._session.merge(
            TorrentFileRow(
                id=record.id,
                user_id=record.user_id.value,
                created_at=record.created_at,
                content=record.content,
                data=_data(record),
            )
        )
        await self._session.flush()

    async def get(
        self, record_id: UUID, *, for_update: bool = False
    ) -> TorrentFileRecord | None:
        row = await self._session.get(
            TorrentFileRow, record_id, with_for_update=for_update or None
        )
        if row is None:
            return None
        data = row.data
        match = data.get("match")
        file = data.get("file")
        return TorrentFileRecord(
            id=row.id,
            user_id=UserId(row.user_id),
            created_at=row.created_at,
            content=row.content,
            name=data["name"],
            info_hash=data["info_hash"],
            files=tuple(TorrentFile(*item) for item in data["files"]),
            size=data["size"],
            stage=Stage(data["stage"]),
            owned=data["owned"],
            fits=data["fits"],
            match=None if match is None else TitleMatch(**match),
            doubt=data["doubt"],
            options=tuple(TitleMatch(**item) for item in data["options"]),
            measured_mbps=data["measured_mbps"],
            bitrate_mbps=data["bitrate_mbps"],
            advice=data["advice"],
            limiter=data["limiter"],
            check=data["check"],
            file=None if file is None else facts_from_json(file),
            reason=data["reason"],
            auto=data["auto"],
            choice=None if data["choice"] is None else Choice(data["choice"]),
            note=data["note"],
        )


def _data(record: TorrentFileRecord) -> dict[str, Any]:
    return {
        "name": record.name,
        "info_hash": record.info_hash,
        "files": [[f.id, f.length, f.path] for f in record.files],
        "size": record.size,
        "stage": record.stage.value,
        "owned": record.owned,
        "fits": record.fits,
        "match": None if record.match is None else asdict(record.match),
        "doubt": record.doubt,
        "options": [asdict(option) for option in record.options],
        "measured_mbps": record.measured_mbps,
        "bitrate_mbps": record.bitrate_mbps,
        "advice": record.advice,
        "limiter": record.limiter,
        "check": record.check,
        "file": None if record.file is None else facts_to_json(record.file),
        "reason": record.reason,
        "auto": record.auto,
        "choice": None if record.choice is None else record.choice.value,
        "note": record.note,
    }
