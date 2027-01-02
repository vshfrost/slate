"""Акаунти: чиї перегляди. Поки один, «Спільний», його створює міграція 0051."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class ViewerRow(Base):
    __tablename__ = "viewers"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
