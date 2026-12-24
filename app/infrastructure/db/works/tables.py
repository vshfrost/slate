"""Твори журналу: до них належать додавання (`views`) і записи «переглянуто» (`played`)."""

from uuid import UUID

from sqlalchemy import LargeBinary, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class WorkRow(Base):
    __tablename__ = "works"
    # Один id TMDB — один твір; твори без id (NULL) не обмежені.
    __table_args__ = (UniqueConstraint("kind", "tmdb_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(Text)
    other_title: Mapped[str] = mapped_column(Text, server_default=text("''"))
    year: Mapped[int | None]
    tmdb_id: Mapped[int | None]
    imdb_id: Mapped[str | None] = mapped_column(Text)
    overview: Mapped[str] = mapped_column(Text, server_default=text("''"))
    poster_url: Mapped[str | None] = mapped_column(Text)
    # Копії постера: NULL — ще не завантажено.
    poster: Mapped[bytes | None] = mapped_column(LargeBinary)
    poster_small: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Серіал ще виходить за TVmaze; NULL — невідомо.
    running: Mapped[bool | None]
