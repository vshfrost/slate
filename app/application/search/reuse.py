"""Той самий запит бере готовий пошук чи чекає на той, що йде: кого брати й що з нього робити."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from application.ports.searches import SearchRecord
from application.search import replies
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.search.reuse import REUSE_WINDOW


@dataclass(frozen=True, slots=True)
class Reusable:
    record: SearchRecord
    done: bool  # перевірено все: видачу можна віддати одразу


@dataclass(frozen=True, slots=True)
class Asker:
    """Хто й чим питає: свій запис пошуку, запит із чату чи борди, автор і канал."""

    search_id: UUID
    query: str
    user_id: UserId | None
    channel: Channel | None


def pick(candidates: Iterable[SearchRecord], now: datetime) -> Reusable | None:
    """Найновіший придатний пошук: завершений не раніше ніж `REUSE_WINDOW` тому чи той, що йде не довше за це.

    Впалий, пошук листа очікування й той, що сам чекає на інший, не беруться.
    """
    for record in candidates:
        if record.failure or record.wait_id is not None:
            continue
        if record.pending and record.follows is not None:
            continue
        finished = record.finished_at
        if (
            finished is not None
            and not record.pending
            and not replies.is_checking(record)
        ):
            if now - finished < REUSE_WINDOW:
                return Reusable(record, done=True)
        elif now - record.created_at < REUSE_WINDOW:
            return Reusable(record, done=False)
    return None


def waiting(
    record: SearchRecord | None,
    asker: Asker,
    *,
    now: datetime,
    key: str,
    follows: UUID | None,
) -> SearchRecord:
    """Запис пошуку без рядків: його воркер ще не шукав (`follows` — чекає на пошук, що йде)."""
    base = record or SearchRecord(
        id=asker.search_id,
        query=asker.query,
        created_at=now,
        message_id="",
        rows=(),
        user_id=asker.user_id,
        channel=asker.channel,
    )
    return replace(base, pending=True, reuse_key=key, follows=follows)


def copy_of(leader: SearchRecord, asker: Asker, *, now: datetime) -> SearchRecord:
    """Та сама видача для нової людини: власні повідомлення й автор, час завершення лишається справжнім."""
    return replace(
        leader,
        id=asker.search_id,
        query=asker.query,
        created_at=now,
        message_id="",
        shown="",
        addressed=False,
        user_id=asker.user_id,
        channel=asker.channel,
        pending=False,
        follows=None,
        space_left=None,
        space_counted=False,
    )
