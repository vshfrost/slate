"""«Що шукати?»: запитання після `/find` без назви й відповідь на нього.

Запитання лежить у базі, тож відповідь працює і після перезапуску процесу. Відповісти може лише той,
кого питали, і лише раз.
"""

from collections.abc import Callable
from dataclasses import dataclass

from application.chat import replies
from application.ports.clock import Clock
from application.ports.messenger import Questioner
from application.ports.questions import QuestionsUnitOfWork
from domain.identity.ids import UserId


@dataclass(frozen=True, kw_only=True)
class FindQuestion:
    uow: Callable[[], QuestionsUnitOfWork]
    questioner: Questioner
    clock: Clock

    async def ask(self, user_id: UserId, *, reply_to: str | None) -> None:
        question_id = await self.questioner.ask(
            replies.find_question(user_id), reply_to=reply_to
        )
        async with self.uow() as tx:
            await tx.questions.add(question_id, user_id, self.clock.now())
            await tx.commit()

    async def claim(self, question_id: str, user_id: UserId) -> bool:
        async with self.uow() as tx:
            claimed = await tx.questions.claim(question_id, user_id)
            await tx.commit()
        return claimed
