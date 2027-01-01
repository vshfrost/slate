"""Дзвіночок борди: сповіщення, прочитане й прибрання.

Сповіщення — це події `board_events` із видом (`BoardEvent.notice`): slate зберігає їх і без Telegram. Борда була
закрита — пропущене чекає. Прочитане спільне для всіх (акаунтів нема): відкриття дзвіночка читає все. Сповіщення
старші за `KEEP` зникають зі списку й з лічильника.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Literal, Protocol
from uuid import UUID

from application.board.notice_actions import LABELS, actions_of
from application.board.wall import WAIT_PREFIX
from application.ports.board import BoardEvent, BoardUnitOfWork
from application.ports.clock import Clock
from application.ports.messenger import NoticeKind, SubjectKind
from application.ports.viewing import ViewingUnitOfWork
from application.ports.waitlist import WaitlistUnitOfWork
from application.ports.works import WorksUnitOfWork
from domain.shared.errors import NotFound

KEEP = timedelta(days=30)
SHOWN = 100  # скільки найновіших віддає список
SNIPPET = 200  # довший текст події в дзвіночку обрізається


class NoticesUnitOfWork(
    BoardUnitOfWork, WorksUnitOfWork, WaitlistUnitOfWork, ViewingUnitOfWork, Protocol
):
    """Події борди, твори, лист очікування й журнал: за записом дзвіночок знаходить тайтл, знайдене чи версію."""


@dataclass(frozen=True, slots=True)
class NoticeLink:
    """Куди веде сповіщення: тайтл, пошук чи лист очікування."""

    kind: Literal["title", "search", "wait"]
    id: str
    season: int | None = None  # сезон, який відкрити; `None` — не задано
    release: str | None = (
        None  # hash версії, яку відкрити; `None` — не задано чи її вже прибрано
    )


@dataclass(frozen=True, slots=True)
class NoticeAction:
    """Дія, яку сповіщення пропонує: `action` — її ім'я для `POST …/actions/<action>`."""

    action: str
    label: str


@dataclass(frozen=True, slots=True)
class Notice:
    id: UUID
    kind: NoticeKind
    title: str
    text: str
    at: datetime
    unread: bool
    link: NoticeLink | None
    actions: list[NoticeAction]  # порожньо, коли дій нема чи питання закрито
    resolved: str | None  # чим закрито питання: що вирішено й де
    season: int | None = None
    episodes: list[int] = field(
        default_factory=list
    )  # нові серії; порожньо — не про серії
    poster: str | None = None


@dataclass(frozen=True, slots=True)
class Notices:
    unread: int
    items: list[Notice]


@dataclass(frozen=True, kw_only=True)
class BoardNotices:
    uow: Callable[[], NoticesUnitOfWork]
    clock: Clock

    async def list(self) -> Notices:
        since = self.clock.now() - KEEP
        async with self.uow() as tx:
            events = await tx.board.notices(since=since, limit=SHOWN)
            unread = await tx.board.unread_notices(since=since)
            items = [
                await _notice(tx, event, event.notice)
                for event in events
                if event.notice is not None
            ]
        return Notices(unread=unread, items=items)

    async def read(self) -> None:
        async with self.uow() as tx:
            await tx.board.read_notices(now=self.clock.now())
            await tx.commit()

    async def dismiss(self, notice_id: UUID) -> None:
        async with self.uow() as tx:
            if not await tx.board.drop_notice(notice_id):
                raise NotFound("Сповіщення нема")
            await tx.commit()


async def _notice(tx: NoticesUnitOfWork, event: BoardEvent, kind: NoticeKind) -> Notice:
    text = event.text.strip()
    if len(text) > SNIPPET:
        text = text[: SNIPPET - 1] + "…"
    return Notice(
        id=event.id,
        kind=kind,
        title=event.title,
        text=text,
        at=event.created_at,
        unread=event.read_at is None,
        link=await _link(tx, event),
        season=None if event.details is None else event.details.season,
        episodes=[] if event.details is None else list(event.details.episodes),
        poster=None if event.details is None else event.details.poster,
        actions=[NoticeAction(name, LABELS[name]) for name in actions_of(event)],
        resolved=event.resolved,
    )


async def _wait_link(tx: NoticesUnitOfWork, subject_id: str) -> NoticeLink:
    """Знайдене, яке ще чекає рішення, — його картка; решта (вирішене, прибране) — лист очікування."""
    try:
        entry = await tx.waitlist.get(UUID(hex=subject_id))
    except ValueError:
        return NoticeLink("wait", "")
    if entry is None or not entry.found:
        return NoticeLink("wait", "")
    return NoticeLink("title", WAIT_PREFIX + entry.id.hex)


async def _link(tx: NoticesUnitOfWork, event: BoardEvent) -> NoticeLink | None:
    link = await _subject_link(tx, event)
    details = event.details
    if link is None or details is None:
        return link
    return replace(
        link,
        season=details.season,
        release=await _release(tx, link, details.release),
    )


async def _release(
    tx: NoticesUnitOfWork, link: NoticeLink, release: str | None
) -> str | None:
    """Версія, яку відкрити, якщо вона ще є в тайтлі; прибрану чи чужу не віддаємо."""
    if release is None or link.kind != "title":
        return None
    try:
        work_id = UUID(link.id)
    except ValueError:
        return None
    versions = await tx.viewing.versions_of_work(work_id)
    return release if release.lower() in {v.info_hash for v in versions} else None


async def _subject_link(tx: NoticesUnitOfWork, event: BoardEvent) -> NoticeLink | None:
    subject = event.subject
    if subject is None:
        return None
    match subject.kind:
        case SubjectKind.SEARCH:
            return NoticeLink("search", subject.id)
        case SubjectKind.TITLE:
            return NoticeLink("title", subject.id)
        case SubjectKind.WAITLIST:
            return await _wait_link(tx, subject.id)
        case SubjectKind.RECORD:
            try:
                work = await tx.works.of_view(UUID(hex=subject.id))
            except ValueError:
                return None
            return None if work is None else NoticeLink("title", str(work.id))
