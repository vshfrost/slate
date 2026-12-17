"""Таблиця стану авторемуксу."""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class RemuxRow(Base):
    __tablename__ = "remuxes"

    info_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    state: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text)
    attempts: Mapped[int]
    told: Mapped[str] = mapped_column(Text)
