"""Порт сховища запитань, на які бот чекає відповіді."""

from datetime import datetime
from typing import Protocol

from application.ports.unit_of_work import UnitOfWork
from domain.identity.ids import UserId


class QuestionRepository(Protocol):
    async def add(
        self, question_id: str, user_id: UserId, asked_at: datetime
    ) -> None: ...

    async def claim(self, question_id: str, user_id: UserId) -> bool:
        """Знімає запитання, якщо воно чекає саме цю людину; вдруге — `False`."""
        ...


class QuestionsUnitOfWork(UnitOfWork, Protocol):
    @property
    def questions(self) -> QuestionRepository: ...
