"""Твір (фільм чи серіал), до якого належать додавання й перегляди."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkFacts:
    """Що відомо про твір у мить додавання. Без `tmdb_id` каталог мовчав чи збіг був сумнівний."""

    kind: Literal["movie", "tv"]
    title: str
    other_title: str = ""  # назва другою мовою
    year: int | None = None
    tmdb_id: int | None = None
    imdb_id: str | None = None
    overview: str = ""
    poster_url: str | None = None  # https-адреса в TMDB; копію віддає slate


@dataclass(frozen=True, slots=True, kw_only=True)
class Work:
    id: UUID
    kind: Literal["movie", "tv"]
    title: str
    other_title: str = ""
    year: int | None = None
    tmdb_id: int | None = None
    imdb_id: str | None = None
    overview: str = ""
    poster_url: str | None = None
    has_poster: bool = False  # копію постера вже збережено
    # Дані картки з каталогу; `None` — невідомо. Жанри англійською.
    genres: tuple[str, ...] | None = None
    runtime_min: int | None = None  # фільм
    seasons: int | None = None  # серіал
    card_details_at: datetime | None = None  # коли питали каталог; `None` — ще ні
