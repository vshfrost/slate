"""Хід пошуку: окреме повідомлення, яке з'являється через 10 с, якщо результату ще нема, і правиться раз на 10 с.

«Зрозумів, шукаю …» не чіпається: Telegram не править повідомлення з постійною кнопкою. Повідомлення про хід шлеться
лише в канал, де людина пише (`local`), тож на борді його нема. Усе потрібне лежить у даних задачі й у записі пошуку,
тож перезапуск slate нічого не губить.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from application.chat.origin import acting_from
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import (
    MessageEdit,
    Messenger,
    MessengerUnavailable,
    SentMessage,
)
from application.ports.searches import SearchRecord, SearchUnitOfWork
from application.search import replies
from domain.identity.channel import Channel
from domain.search.check_order import check_order
from domain.search.progress import progress_line

SEARCH_PROGRESS_JOB = "search_progress"
PROGRESS_EVERY = timedelta(seconds=10)
MAX_TICKS = 360  # година: далі пошук уже не чекаємо, повідомлення лишається як є


@dataclass(frozen=True, slots=True)
class Tick:
    """Одна дія ходу пошуку: що за пошук, де повідомлення про хід (`""` — ще не надіслане) і що в ньому зараз."""

    search_id: str
    query: str
    channel: Channel | None
    message_id: str
    shown: str
    number: int


async def schedule(queue: JobQueue, clock: Clock, tick: Tick) -> None:
    """Ставить наступну дію через `PROGRESS_EVERY`; ключ — пошук і номер, тож повтор нічого не задвоює."""
    payload: dict[str, JsonValue] = {
        "search_id": tick.search_id,
        "query": tick.query,
        "message_id": tick.message_id,
        "shown": tick.shown,
        "tick": tick.number,
    }
    if tick.channel is not None:
        payload["channel"] = tick.channel.value
    await queue.enqueue(
        SEARCH_PROGRESS_JOB,
        payload,
        unique_key=f"{SEARCH_PROGRESS_JOB}:{tick.search_id}:{tick.number}",
        run_at=clock.now() + PROGRESS_EVERY,
    )


def _line(record: SearchRecord | None) -> str:
    """Скільки роздач піде на перевірку й скільки з них перевірено; запису ще нема — трекери питають."""
    if record is None:
        return progress_line(0, 0)
    order = check_order(record.rows, record.languages)
    return progress_line(len(order), sum(bool(record.rows[i].check) for i in order))


def _final(record: SearchRecord | None) -> str | None:
    """Чим закінчити повідомлення: результат уже надіслано чи пошук упав; `None` — пошук іде."""
    if record is None:
        return None
    if record.message_id:
        return replies.PROGRESS_DONE
    return replies.PROGRESS_FAILED if record.failure else None


@dataclass(frozen=True, kw_only=True)
class SearchProgress:
    uow: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    refused: Callable[[], None] = lambda: (
        None
    )  # канал не прийняв повідомлення чи правку

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        tick = Tick(
            search_id=str(payload["search_id"]),
            query=str(payload["query"]),
            channel=Channel.parse(payload.get("channel")),
            message_id=str(payload["message_id"]),
            shown=str(payload["shown"]),
            number=int(str(payload["tick"])),
        )
        async with self.uow() as tx:
            record = await tx.searches.get(UUID(tick.search_id))
        final = _final(record)
        if not tick.message_id and final is not None:
            return  # результат чи помилка прийшли раніше: про хід казати нічого
        text = final or _line(record)
        shown = tick.shown
        message_id = tick.message_id
        if text != shown:
            try:
                message_id = await self._show(tick, text)
                shown = text
            except MessengerUnavailable:
                # Пошук іде далі: наступна дія спробує знову.
                self.refused()
        if (final is not None and shown == final) or tick.number >= MAX_TICKS:
            return
        await schedule(
            self.queue,
            self.clock,
            Tick(
                tick.search_id,
                tick.query,
                tick.channel,
                message_id,
                shown,
                tick.number + 1,
            ),
        )

    async def _show(self, tick: Tick, text: str) -> str:
        """Надсилає повідомлення про хід чи править те, що вже є; повертає його id."""
        if tick.message_id:
            await self.messenger.edit(
                SentMessage(tick.message_id), MessageEdit(text=text)
            )
            return tick.message_id
        with acting_from(tick.channel):
            sent = await self.messenger.send(replies.progress(tick.query, text))
        return sent.id
