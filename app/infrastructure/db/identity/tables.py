"""Таблиці контексту identity."""

from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, String, text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'user')", name="role"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(16))


class TelegramUserRow(Base):
    """Прив'язка людини в Telegram до користувача slate."""

    __tablename__ = "telegram_users"

    # Id людини в каналі чату; один id — один користувач.
    chat_user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    # Імʼя з чату: лише щоб показати, хто дивився.
    name: Mapped[str] = mapped_column(String(64), server_default=text("''"))
    # Порядок додавання людей: «перший» admin — з найменшим числом.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)
