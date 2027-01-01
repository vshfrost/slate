"""Порт сховища запитань, на які бот чекає відповіді."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork
from domain.identity.ids import UserId


class QuestionRepository(Protocol):
    async def add(
        self,
        question_id: str,
        user_id: UserId,
        asked_at: datetime,
        *,
        view_id: UUID | None = None,
    ) -> None:
        """`view_id` — запис, про нотатку до якого питаємо; `None` — «Що шукати?»."""
        ...

    async def waiting(self, question_id: str) -> bool:
        """Чи на запитання ще не відповіли."""
        ...

    async def claim(self, question_id: str, user_id: UserId) -> bool:
        """Знімає «Що шукати?», якщо воно чекає саме цю людину; вдруге — `False`."""
        ...

    async def claim_note(self, question_id: str, user_id: UserId) -> UUID | None:
        """Те саме для запитання про нотатку; повертає її запис."""
        ...


class QuestionsUnitOfWork(UnitOfWork, Protocol):
    @property
    def questions(self) -> QuestionRepository: ...
