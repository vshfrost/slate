"""Порти крапки в Jellyfin: картинки предметів (постер, горизонтальна картинка, картинка серії), малювання й збережені оригінали."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from application.ports.series import SeriesUnitOfWork
from application.ports.wall import WallUnitOfWork

PRIMARY = "Primary"  # постер фільму й серіалу, картинка серії
THUMB = "Thumb"  # горизонтальна картинка серіалу


@dataclass(frozen=True, slots=True)
class Poster:
    """Картинка предмета Jellyfin: `tag` — її адреса, що міняється разом із нею."""

    tag: str
    data: bytes
    content_type: str


@dataclass(frozen=True, slots=True)
class DotRecord:
    """Картинка предмета, яку slate змінив: оригінал, що вернеться байт у байт, і що записано."""

    item_id: str
    original: bytes
    original_type: str
    dotted_sha: (
        str  # sha256 картинки з крапкою: за нею впізнаємо власний запис після збою
    )
    dotted_tag: str | None = None  # `None` — запис ще не підтверджено
    image: str = PRIMARY  # тип картинки Jellyfin: `Primary` чи `Thumb`


class PosterImages(Protocol):
    """Картинки предметів Jellyfin. Усі методи: `MediaServerUnavailable`, якщо Jellyfin не відповів."""

    async def tags(
        self, item_ids: Collection[str], image: str = PRIMARY
    ) -> dict[str, str | None]:
        """Адреса картинки `image` кожного предмета; `None` — картинки нема; предмета нема — нема й ключа."""
        ...

    async def read(self, item_id: str, image: str = PRIMARY) -> Poster | None:
        """Картинка як є, без перетворень; `None` — предмета чи картинки нема."""
        ...

    async def write(
        self, item_id: str, data: bytes, content_type: str, image: str = PRIMARY
    ) -> str:
        """Замінює картинку; повертає її нову адресу."""
        ...

    async def episodes_of(
        self, series_id: str, paths: Collection[str]
    ) -> dict[str, str]:
        """Серії серіалу за шляхами `.strm` від кореня теки (`Назва (рік)/Season 01/…strm`) → id серії; яких Jellyfin ще не бачить, нема."""
        ...

    async def playing(self) -> set[str]:
        """Id предметів, що зараз відтворюють: фільм чи серіал (для серії — серіал) разом із самою серією."""
        ...


class PosterDot(Protocol):
    def apply(self, image: bytes, content_type: str) -> tuple[bytes, str]:
        """Картинка з крапкою й її тип; формат той самий (jpeg чи png), розмір не міняється."""
        ...


class DotRepository(Protocol):
    async def start(self, at: datetime) -> datetime:
        """Коли slate почав ставити крапки: перший виклик запам'ятовує `at`, далі віддає запам'ятоване."""
        ...

    async def all(self) -> list[DotRecord]: ...

    async def save(self, record: DotRecord) -> None: ...

    async def delete(self, item_id: str, image: str = PRIMARY) -> None: ...


class DotsUnitOfWork(WallUnitOfWork, SeriesUnitOfWork, Protocol):
    @property
    def dots(self) -> DotRepository: ...
