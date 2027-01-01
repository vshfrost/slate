"""Кнопки під полем вводу після запитання без відповіді.

Запитання з полем відповіді прибирає їх у Telegram, а повертає лише нове повідомлення з ними. Відповідь отримує
таке повідомлення від самого бота; без відповіді його шле відкладена задача черги, тож перезапуск slate її не губить.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta

from application.chat import replies
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import Messenger, OutgoingMessage, Questioner
from application.ports.questions import QuestionsUnitOfWork

KEYBOARD_RETURN_JOB = "keyboard_return"
KEYBOARD_RETURN_AFTER = timedelta(minutes=1)


@dataclass(frozen=True, kw_only=True)
class ReturningQuestioner:
    """`Questioner`, що разом із запитанням ставить у чергу повернення кнопок."""

    questioner: Questioner
    queue: JobQueue
    clock: Clock

    async def ask(self, message: OutgoingMessage, *, reply_to: str | None) -> str:
        question_id = await self.questioner.ask(message, reply_to=reply_to)
        now = self.clock.now()
        # Час у ключі: в іншій групі Telegram ті самі id повідомлень ідуть знову.
        await self.queue.enqueue(
            KEYBOARD_RETURN_JOB,
            {"question_id": question_id},
            unique_key=f"{KEYBOARD_RETURN_JOB}:{question_id}:{now.isoformat()}",
            run_at=now + KEYBOARD_RETURN_AFTER,
        )
        return question_id


@dataclass(frozen=True, kw_only=True)
class KeyboardReturn:
    uow: Callable[[], QuestionsUnitOfWork]
    # Лише зовнішній канал, повз розсилку: на борді цього повідомлення нема. `None` — каналу нема.
    messenger: Messenger | None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        async with self.uow() as tx:
            waiting = await tx.questions.waiting(str(payload["question_id"]))
        if waiting and self.messenger is not None:
            await self.messenger.send(replies.keyboard_back())
