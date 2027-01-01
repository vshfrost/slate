"""Сховище подій борди на AsyncSession того ж unit of work."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.board import BoardEvent, Delivery
from application.ports.messenger import (
    BlockKind,
    Button,
    CardBlock,
    EventDetails,
    MessageEdit,
    NoticeKind,
    Subject,
    SubjectKind,
)
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from infrastructure.db.board.tables import BoardDeliveryRow, BoardEventRow


class SqlAlchemyBoardRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, event: BoardEvent, *, channels: Sequence[Channel]) -> None:
        self._session.add(
            BoardEventRow(
                id=event.id,
                created_at=event.created_at,
                title=event.title,
                text=event.text,
                image=event.image,
                buttons=_buttons_json(event.buttons),
                mention=None if event.mention is None else event.mention.value,
                keyboard_button=event.keyboard_button,
                card=_card_json(event.card),
                subject_kind=None if event.subject is None else event.subject.kind,
                subject_id=None if event.subject is None else event.subject.id,
                version=event.version,
                notice=None if event.notice is None else event.notice.value,
                read_at=event.read_at,
                details=_details_json(event.details),
            )
        )
        await self._session.flush()
        for channel in channels:
            self._session.add(
                BoardDeliveryRow(event_id=event.id, channel=channel.value, version=0)
            )
        await self._session.flush()

    async def get(self, event_id: UUID) -> BoardEvent | None:
        row = await self._session.get(BoardEventRow, event_id)
        return None if row is None else _event(row)

    async def edit(self, event_id: UUID, change: MessageEdit) -> BoardEvent | None:
        row = await self._session.get(BoardEventRow, event_id, with_for_update=True)
        if row is None:
            return None
        if change.title is not None:
            row.title = change.title
        if change.text is not None:
            row.text = change.text
        if change.image is not None:
            row.image = change.image
        if change.buttons is not None:
            row.buttons = _buttons_json(change.buttons)
        if change.card is not None:
            row.card = _card_json(change.card)
        if change.notice is not None:
            # Правка, що робить подію сповіщенням, робить його й новим.
            row.notice = change.notice.value
            row.read_at = None
        row.version += 1
        await self._session.flush()
        return _event(row)

    async def notices(self, *, since: datetime, limit: int) -> list[BoardEvent]:
        rows = await self._session.scalars(
            select(BoardEventRow)
            .where(BoardEventRow.notice.is_not(None), BoardEventRow.created_at >= since)
            .order_by(BoardEventRow.seq.desc())
            .limit(limit)
        )
        return [_event(row) for row in rows]

    async def unread_notices(self, *, since: datetime) -> int:
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(BoardEventRow)
                .where(
                    BoardEventRow.notice.is_not(None),
                    BoardEventRow.read_at.is_(None),
                    BoardEventRow.created_at >= since,
                )
            )
            or 0
        )

    async def read_notices(self, *, now: datetime) -> None:
        await self._session.execute(
            update(BoardEventRow)
            .where(BoardEventRow.notice.is_not(None), BoardEventRow.read_at.is_(None))
            .values(read_at=now)
        )

    async def resolve(self, event_id: UUID, resolution: str) -> bool:
        won = await self._session.scalar(
            update(BoardEventRow)
            .where(BoardEventRow.id == event_id, BoardEventRow.resolved.is_(None))
            .values(resolved=resolution)
            .returning(BoardEventRow.id)
        )
        return won is not None

    async def reopen(self, event_id: UUID) -> None:
        await self._session.execute(
            update(BoardEventRow)
            .where(BoardEventRow.id == event_id)
            .values(resolved=None)
        )

    async def drop_notice(self, event_id: UUID) -> bool:
        row = await self._session.get(BoardEventRow, event_id, with_for_update=True)
        if row is None or row.notice is None:
            return False
        row.notice = None
        await self._session.flush()
        return True

    async def recent(self, *, limit: int) -> list[BoardEvent]:
        rows = await self._session.scalars(
            select(BoardEventRow).order_by(BoardEventRow.seq.desc()).limit(limit)
        )
        return [_event(row) for row in rows]

    async def delivery(
        self, event_id: UUID, channel: Channel, *, for_update: bool = False
    ) -> Delivery | None:
        row = await self._session.get(
            BoardDeliveryRow,
            (event_id, channel.value),
            with_for_update=for_update or None,
        )
        if row is None:
            return None
        return Delivery(
            event_id=row.event_id,
            channel=Channel(row.channel),
            sent_id=row.sent_id,
            version=row.version,
        )

    async def mark_delivered(
        self, event_id: UUID, channel: Channel, *, sent_id: str, version: int
    ) -> None:
        await self._session.execute(
            update(BoardDeliveryRow)
            .where(
                BoardDeliveryRow.event_id == event_id,
                BoardDeliveryRow.channel == channel.value,
            )
            .values(sent_id=sent_id, version=version)
        )


def _button_json(button: Button) -> dict[str, Any]:
    return {
        "text": button.text,
        "action": button.action.value,
        "args": dict(button.args),
        "primary": button.primary,
    }


def _buttons_json(rows: tuple[tuple[Button, ...], ...]) -> list[list[dict[str, Any]]]:
    return [[_button_json(b) for b in row] for row in rows]


def _card_json(card: tuple[CardBlock, ...] | None) -> list[dict[str, Any]] | None:
    if card is None:
        return None
    return [
        {
            "kind": block.kind.value,
            "text": block.text,
            "buttons": [_button_json(b) for b in block.buttons],
        }
        for block in card
    ]


def _details_json(details: EventDetails | None) -> dict[str, Any] | None:
    if details is None:
        return None
    return {
        "season": details.season,
        "episodes": list(details.episodes),
        "release": details.release,
        "poster": details.poster,
    }


def _details(data: dict[str, Any] | None) -> EventDetails | None:
    if data is None:
        return None
    return EventDetails(
        season=data.get("season"),
        episodes=tuple(data.get("episodes") or ()),
        release=data.get("release"),
        poster=data.get("poster"),
    )


def _button(data: dict[str, Any]) -> Button:
    return Button(
        data["text"],
        Action(data["action"]),
        data["args"],
        primary=bool(data.get("primary", False)),
    )


def _card(rows: list[dict[str, Any]] | None) -> tuple[CardBlock, ...] | None:
    if rows is None:
        return None
    return tuple(
        CardBlock(
            BlockKind(block["kind"]),
            block["text"],
            tuple(_button(b) for b in block["buttons"]),
        )
        for block in rows
    )


def _event(row: BoardEventRow) -> BoardEvent:
    subject = None
    if row.subject_kind is not None and row.subject_id is not None:
        subject = Subject(SubjectKind(row.subject_kind), row.subject_id)
    return BoardEvent(
        id=row.id,
        created_at=row.created_at,
        title=row.title,
        text=row.text,
        image=row.image,
        buttons=tuple(tuple(_button(b) for b in line) for line in row.buttons),
        mention=None if row.mention is None else UserId(row.mention),
        keyboard_button=row.keyboard_button,
        card=_card(row.card),
        subject=subject,
        version=row.version,
        notice=None if row.notice is None else NoticeKind(row.notice),
        read_at=row.read_at,
        resolved=row.resolved,
        details=_details(row.details),
    )
