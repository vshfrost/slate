"""Порти пошуку: індексатор роздач (Prowlarr) і каталог назв (Jellyfin)."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol

from domain.search.releases import FoundRelease
from domain.search.relevance import Work


class IndexUnavailable(Exception):
    """Індексатор не відповів. Текст без адрес і ключів."""


class CatalogUnavailable(Exception):
    """Каталог назв не відповів. Текст без адрес і ключів."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TitleMatch:
    """Знайдений твір: `title` — назва запитаною мовою, `poster` — https-адреса."""

    tmdb_id: int
    kind: Literal["movie", "tv"]
    title: str
    poster: str | None = None
    imdb_id: str | None = None
    year: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkDetails:
    """Назви твору двома мовами й рік виходу; порожньо — невідомо."""

    ua: str = ""
    en: str = ""
    year: int | None = None
    overview: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonFacts:
    """Сезон серіалу за TVmaze: номер і дата виходу першої серії; `None` — дати нема (сезон лише анонсовано)."""

    number: int
    premiere: date | None
    episodes: int | None = None  # серій у сезоні; `None` — каталог не знає


@dataclass(frozen=True, slots=True, kw_only=True)
class CardDetails:
    """Що каталог каже про тайтл для картки борди; `None` — невідомо.

    `genres` завжди англійською, без перекладу. Фільм має `runtime_min`, серіал — `seasons`.
    """

    overview: str = ""  # український опис, а де його нема, англійський
    genres: list[str] | None = None
    runtime_min: int | None = None
    seasons: int | None = None


class CardCatalog(Protocol):
    async def card_details(
        self, tmdb_id: int, kind: Literal["movie", "tv"]
    ) -> CardDetails | None:
        """Опис, жанри, тривалість фільму чи сезони серіалу для картки; `None` — каталог тайтла не знає.

        Raises: CatalogUnavailable: каталог чи TVmaze не відповіли.
        """
        ...


class ReleaseIndex(Protocol):
    async def search(self, query: str) -> list[FoundRelease]: ...


class TrackerDirectory(Protocol):
    async def names(self) -> list[str]:
        """Назви трекерів, які зараз шукають у Prowlarr; `IndexUnavailable`, якщо Prowlarr не відповів."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class TrackerState:
    """Стан трекера в Prowlarr: `blocked_till` — до коли він тимчасово не питається після збоїв; `None` — не заблоковано."""

    name: str
    enabled: bool
    blocked_till: datetime | None = None


class TrackerStatus(Protocol):
    async def states(self) -> list[TrackerState]:
        """Стан усіх трекерів Prowlarr; `IndexUnavailable`, якщо Prowlarr стану не віддав."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Indexer:
    """Трекер у Prowlarr: `privacy` як у Prowlarr (`public`, `semiPrivate`, `private`); `blocked_till` — як у `TrackerState`."""

    id: int
    name: str
    privacy: str
    enabled: bool
    blocked_till: datetime | None = None


class CheckTimedOut(Exception):
    """Prowlarr не відповів на перевірку трекера за відведений час."""


class TrackerChecks(Protocol):
    async def indexers(self) -> list[Indexer]:
        """Усі трекери Prowlarr; `IndexUnavailable`, якщо Prowlarr їх не віддав."""
        ...

    async def check(self, indexer_id: int) -> Literal["ok", "failed", "gone", "off"]:
        """Одна перевірка трекера без повтору: `gone` — Prowlarr трекера вже не знає, `off` — вимкнений у Prowlarr.

        Raises: CheckTimedOut: Prowlarr не відповів за 30 с.
                IndexUnavailable: Prowlarr недосяжний.
        """
        ...


class MovieRuntimes(Protocol):
    async def runtime_min(self, imdb_id: str) -> int | None:
        """Тривалість фільму за IMDb-id, хвилини; `None` — невідомо чи джерело не відповіло вчасно."""
        ...

    async def original_language(self, imdb_id: str) -> str | None:
        """Мова оригіналу фільму за IMDb-id, код ISO 639-3; `None` — невідомо, джерело не відповіло вчасно чи мов кілька."""
        ...

    async def genres(self, imdb_id: str) -> list[str] | None:
        """Жанри фільму за IMDb-id англійською; `None` — невідомо чи джерело не відповіло вчасно."""
        ...

    async def card_facts(self, imdb_id: str) -> tuple[list[str] | None, int | None]:
        """Жанри й тривалість для картки; `None` — джерело не знає.

        Raises: CatalogUnavailable: джерело не відповіло вчасно — «не знаю» від збою відрізняється.
        """
        ...


class TitleCatalog(Protocol):
    async def find(
        self, title: str, year: int | None, language: str
    ) -> TitleMatch | None: ...

    async def by_id(
        self, tmdb_id: int, kind: Literal["movie", "tv"]
    ) -> TitleMatch | None:
        """Твір за id TMDB; `None` — каталог такого не знає."""
        ...

    async def candidates(
        self, title: str, year: int | None, language: str
    ) -> list[TitleMatch]:
        """Кілька схожих творів із роками, найкращі першими; нічого — порожній список."""
        ...

    async def runtime_min(self, match: TitleMatch) -> int | None:
        """Тривалість фільму чи серії, хвилини."""
        ...

    async def original_language(self, match: TitleMatch) -> str | None:
        """Мова, якою знято фільм, код ISO 639-3; `None` — невідомо, а також для серіалу."""
        ...

    async def details(self, match: TitleMatch) -> WorkDetails: ...

    async def card_details(
        self, tmdb_id: int, kind: Literal["movie", "tv"]
    ) -> CardDetails | None:
        """Опис, жанри, тривалість фільму чи сезони серіалу для картки; `None` — каталог тайтла не знає.

        Raises: CatalogUnavailable: каталог чи TVmaze не відповіли.
        """
        ...

    async def season_episodes(self, tmdb_id: int, season: int) -> int | None: ...

    async def show_running(self, tmdb_id: int) -> bool | None:
        """Серіал ще виходить (TVmaze `Running`); `False` — завершений чи інший стан; `None` — TVmaze серіалу не знає.

        Raises: CatalogUnavailable: TVmaze не відповів.
        """
        ...

    async def facts(self, match: TitleMatch) -> Work:
        """Назви всіма мовами, рік і сезони твору — для відбору роздач; IMDb-id — для листа очікування."""
        ...

    async def newest_season(self, tmdb_id: int) -> int:
        """Найновіший сезон серіалу, зокрема анонсований; спецвипуски не рахуються."""
        ...

    async def season_list(
        self, tmdb_id: int, *, strict: bool = False
    ) -> list[SeasonFacts] | None:
        """Сезони серіалу з датами виходу, спецвипуски не рахуються; `None` — невідомо: TVmaze серіалу не знає чи не відповів.

        Raises: CatalogUnavailable: лише з `strict`, коли TVmaze не відповів.
        """
        ...
