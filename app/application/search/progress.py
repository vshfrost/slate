"""Хід пошуку в повідомленні «Зрозумів, шукаю …»: задача правила його кожні 10 с, поки нема результату чи помилки.

Нове повідомлення не шлеться. Усе, що задача знає, лежить у її даних і в записі пошуку, тож перезапуск slate нічого не губить.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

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
from domain.search.check_order import check_order
from domain.search.progress import progress_line

SEARCH_PROGRESS_JOB = "search_progress"
PROGRESS_EVERY = timedelta(seconds=10)
MAX_TICKS = 360  # година: далі пошук уже не чекаємо, повідомлення лишається звичайним


@dataclass(frozen=True, slots=True)
class Tick:
    """Одна правка ходу пошуку: що правити й що в повідомленні зараз."""

    search_id: str
    query: str
    message_id: str
    shown: str  # текст повідомлення зараз
    number: int


async def schedule(queue: JobQueue, clock: Clock, tick: Tick) -> None:
    """Ставить правку ходу пошуку через `PROGRESS_EVERY`; ключ — пошук і номер, тож повтор нічого не задвоює."""
    await queue.enqueue(
        SEARCH_PROGRESS_JOB,
        {
            "search_id": tick.search_id,
            "query": tick.query,
            "message_id": tick.message_id,
            "shown": tick.shown,
            "tick": tick.number,
        },
        unique_key=f"{SEARCH_PROGRESS_JOB}:{tick.search_id}:{tick.number}",
        run_at=clock.now() + PROGRESS_EVERY,
    )


def _counts(record: SearchRecord | None) -> tuple[int, int]:
    """Скільки роздач піде на перевірку й скільки з них перевірено; запису ще нема — нічого."""
    if record is None:
        return 0, 0
    order = check_order(record.rows, record.languages)
    return len(order), sum(bool(record.rows[index].check) for index in order)


def _finished(record: SearchRecord | None) -> bool:
    """Результат уже надіслано чи пошук упав."""
    return record is not None and bool(record.message_id or record.failure)


@dataclass(frozen=True, kw_only=True)
class SearchProgress:
    uow: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    refused: Callable[[], None] = lambda: None  # канал не прийняв правку

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        search_id = str(payload["search_id"])
        query = str(payload["query"])
        message_id = str(payload["message_id"])
        shown = str(payload["shown"])
        tick = int(str(payload["tick"]))
        async with self.uow() as tx:
            record = await tx.searches.get(UUID(search_id))
        plain = replies.accepted(query).text
        over = _finished(record) or tick >= MAX_TICKS
        text = plain if over else f"{plain}\n{progress_line(*_counts(record))}"
        if text != shown:
            try:
                await self.messenger.edit(
                    SentMessage(message_id), MessageEdit(text=text)
                )
                shown = text
            except MessengerUnavailable:
                # Пошук іде далі: наступна правка спробує знову.
                self.refused()
        if (over and shown == plain) or tick >= MAX_TICKS:
            return
        await schedule(
            self.queue, self.clock, Tick(search_id, query, message_id, shown, tick + 1)
        )
