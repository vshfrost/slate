"""Застарілий серіал: питання «що робити» замість видалення.

Роздача 30 днів без змін — `CheckSeries` ставить «❗» і одну задачу `series_ask`. Питання йде в усі канали й не
чекає відповіді: нічого не видаляється. Відповідь закриває його всюди: кнопка з іншого каналу чи старого
повідомлення вже каже, що питання закрите.
"""

import contextlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.messenger import Messenger, OutgoingMessage, Subject, SubjectKind
from application.ports.series import SeriesUnitOfWork, SeriesWatch
from application.ports.torrents import TorrentStreamer, TorrentsUnavailable
from application.series import replies
from domain.identity.access import Action
from domain.series.updates import marked_title

SERIES_ASK_JOB = "series_ask"


@dataclass(frozen=True, kw_only=True)
class StaleQuestion:
    uow: Callable[[], SeriesUnitOfWork]
    messenger: Messenger
    streamer: TorrentStreamer
    clock: Clock

    async def ask(self, payload: Mapping[str, JsonValue]) -> None:
        """Задача: питання в усі канали, якщо воно ще відкрите. Окремою задачею: збій чату повторює лише його."""
        watch_id, question = (
            _uuid(payload.get("watch_id")),
            _uuid(payload.get("question")),
        )
        if watch_id is None or question is None:
            return
        async with self.uow() as tx:
            watch = await tx.series.get(watch_id)
            work = (
                None
                if watch is None or watch.tmdb_id is None
                else await tx.works.by_tmdb("tv", watch.tmdb_id)
            )
        if watch is None or not _open(watch, question):
            return
        subject = None if work is None else Subject(SubjectKind.TITLE, str(work.id))
        await self.messenger.send(
            replace(replies.stale_question(watch, question), subject=subject)
        )

    async def press(self, action: Action, data: Mapping[str, object]) -> bool:
        """Кнопка питання. `False` — дані кнопки хибні. Серії й торент лишаються за будь-якої відповіді."""
        watch_id, question = _uuid(data.get("w")), _uuid(data.get("q"))
        if watch_id is None or question is None:
            return False
        async with self.uow() as tx:
            watch = await tx.series.get(watch_id)
            if watch is None or not _open(watch, question):
                answered = None
            else:
                answered = _answer(action, watch, self.clock)
                await tx.series.update(answered)
            await tx.commit()
        if watch is None or answered is None:
            await self.messenger.send(
                OutgoingMessage(title=replies.TITLE, text=replies.CLOSED)
            )
        elif action is Action.STALE_KEEP:
            await self._unmark(watch)
            await self.messenger.send(replies.following(watch))
        elif action is Action.STALE_STOP:
            await self.messenger.send(replies.unwatched(watch))
        else:
            await self.messenger.send(replies.find_other(watch))
        return True

    async def _unmark(self, watch: SeriesWatch) -> None:
        """Назва роздачі без «❗»; не вдалося — це зробить наступна перевірка."""
        if watch.downloaded:
            return
        with contextlib.suppress(TorrentsUnavailable):
            title = (await self.streamer.listed()).get(watch.info_hash)
            if title is not None:
                await self.streamer.rename(
                    watch.info_hash,
                    marked_title(title, fresh=len(watch.fresh), dead=False),
                )


def _open(watch: SeriesWatch, question: UUID) -> bool:
    return watch.enabled and watch.question_id == question and not watch.answered


def _answer(action: Action, watch: SeriesWatch, clock: Clock) -> SeriesWatch:
    if action is Action.STALE_KEEP:
        # Відлік 30 днів іде від відповіді.
        return replace(
            watch,
            changed_at=clock.now(),
            dead_at=None,
            question_id=None,
            answered=False,
        )
    if action is Action.STALE_STOP:
        return replace(
            watch, enabled=False, off_reason="", question_id=None, answered=False
        )
    return replace(watch, answered=True)


def _uuid(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(hex=value)
    except ValueError:
        return None
