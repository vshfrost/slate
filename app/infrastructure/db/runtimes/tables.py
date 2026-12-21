"""Таблиця знайдених тривалостей фільмів: по рядку на IMDb-id."""

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class MovieRuntimeRow(Base):
    __tablename__ = "movie_runtimes"

    imdb_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    minutes: Mapped[int] = mapped_column(Integer)
