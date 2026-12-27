"""Запис пошуку як JSON: у таблиці пошуків і в знімку видачі, який лист очікування зберігає в пропозиції."""

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from application.ports.media import TitleMatch
from application.ports.searches import SearchRecord, SearchRow
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.settings.values import DEFAULT_LANGUAGES, DEFAULT_MIN_QUALITY


def record_data(record: SearchRecord) -> dict[str, Any]:
    """Усе, крім id, часу, запиту, повідомлення й автора: вони мають свої колонки."""
    return {
        "rows": [asdict(row) for row in record.rows],
        "rated": record.rated,
        "trailers": record.trailers,
        "dropped": record.dropped,
        "notes": list(record.notes),
        "title": record.title,
        "year": record.year,
        "original": record.original,
        "channel": None if record.channel is None else record.channel.value,
        "match": None if record.match is None else asdict(record.match),
        "pending": record.pending,
        "failure": record.failure,
        "languages": list(record.languages),
        "foreign": record.foreign,
        "below": record.below,
        "min_quality": record.min_quality,
        "screeners": record.screeners,
        "space_left": record.space_left,
        "space_counted": record.space_counted,
        "shown": record.shown,
        "addressed": record.addressed,
        "wait_id": None if record.wait_id is None else record.wait_id.hex,
        "reuse_key": record.reuse_key,
        "finished_at": None
        if record.finished_at is None
        else record.finished_at.isoformat(),
        "follows": None if record.follows is None else record.follows.hex,
        "chosen": record.chosen,
        "season": record.season,
    }


@dataclass(frozen=True, slots=True)
class RecordHead:
    """Поля запису пошуку, що мають свої колонки."""

    id: UUID
    query: str
    created_at: datetime
    message_id: str
    user_id: UUID | None


def restore_record(head: RecordHead, data: dict[str, Any]) -> SearchRecord:
    return SearchRecord(
        id=head.id,
        query=head.query,
        created_at=head.created_at,
        message_id=head.message_id,
        user_id=None if head.user_id is None else UserId(head.user_id),
        rows=tuple(SearchRow.restore(item) for item in data["rows"]),
        rated=data["rated"],
        trailers=data["trailers"],
        dropped=data.get("dropped", 0),
        notes=tuple(data["notes"]),
        title=data.get("title", ""),
        year=data.get("year"),
        original=data.get("original", ""),
        channel=Channel.parse(data.get("channel")),
        match=TitleMatch(**match) if (match := data.get("match")) else None,
        pending=data.get("pending", False),
        failure=data.get("failure", ""),
        languages=tuple(data.get("languages", DEFAULT_LANGUAGES)),
        foreign=data.get("foreign", 0),
        below=data.get("below", 0),
        min_quality=data.get("min_quality", DEFAULT_MIN_QUALITY),
        screeners=data.get("screeners", False),
        space_left=data.get("space_left"),
        space_counted=data.get("space_counted", False),
        shown=data.get("shown", ""),
        addressed=data.get("addressed", False),
        wait_id=None if (wait_id := data.get("wait_id")) is None else UUID(hex=wait_id),
        reuse_key=data.get("reuse_key", ""),
        finished_at=None
        if (finished := data.get("finished_at")) is None
        else datetime.fromisoformat(finished),
        follows=None if (follows := data.get("follows")) is None else UUID(hex=follows),
        chosen=data.get("chosen", False),
        season=data.get("season"),
    )
