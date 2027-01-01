"""Запитання на AsyncSession того ж unit of work."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.questions import QuestionRepository
from domain.identity.ids import UserId
from infrastructure.db.questions.tables import QuestionRow


class SqlAlchemyQuestionRepository(QuestionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self,
        question_id: str,
        user_id: UserId,
        asked_at: datetime,
        *,
        view_id: UUID | None = None,
    ) -> None:
        self._session.add(
            QuestionRow(
                id=question_id,
                user_id=user_id.value,
                asked_at=asked_at,
                view_id=view_id,
            )
        )

    async def waiting(self, question_id: str) -> bool:
        return await self._session.get(QuestionRow, question_id) is not None

    async def claim(self, question_id: str, user_id: UserId) -> bool:
        # Один DELETE: дві відповіді не знімуть запитання двічі.
        claimed = await self._session.scalar(
            delete(QuestionRow)
            .where(
                QuestionRow.id == question_id,
                QuestionRow.user_id == user_id.value,
                QuestionRow.view_id.is_(None),
            )
            .returning(QuestionRow.id)
        )
        return claimed is not None

    async def claim_note(self, question_id: str, user_id: UserId) -> UUID | None:
        return await self._session.scalar(
            delete(QuestionRow)
            .where(
                QuestionRow.id == question_id,
                QuestionRow.user_id == user_id.value,
                QuestionRow.view_id.is_not(None),
            )
            .returning(QuestionRow.view_id)
        )
