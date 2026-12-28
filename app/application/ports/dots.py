"""Порти крапки на постері в Jellyfin: картинки предметів, малювання й збережені оригінали."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from application.ports.wall import WallUnitOfWork


@dataclass(frozen=True, slots=True)
class Poster:
    """Постер предмета Jellyfin: `tag` — адреса картинки, що міняється разом із нею."""

    tag: str
    data: bytes
    content_type: str


@dataclass(frozen=True, slots=True)
class DotRecord:
    """Предмет, постер якого slate змінив: оригінал, що вернеться байт у байт, і що записано."""

    item_id: str
    original: bytes
    original_type: str
    dotted_sha: (
        str  # sha256 картинки з крапкою: за нею впізнаємо власний запис після збою
    )
    dotted_tag: str | None = None  # `None` — запис ще не підтверджено


class PosterImages(Protocol):
    """Картинки предметів Jellyfin. Усі методи: `MediaServerUnavailable`, якщо Jellyfin не відповів."""

    async def tags(self, item_ids: Collection[str]) -> dict[str, str | None]:
        """Адреса постера кожного предмета; `None` — постера нема; предмета нема — нема й ключа."""
        ...

    async def read(self, item_id: str) -> Poster | None:
        """Постер як є, без перетворень; `None` — предмета чи постера нема."""
        ...

    async def write(self, item_id: str, data: bytes, content_type: str) -> str:
        """Замінює постер; повертає його нову адресу."""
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

    async def delete(self, item_id: str) -> None: ...


class DotsUnitOfWork(WallUnitOfWork, Protocol):
    @property
    def dots(self) -> DotRepository: ...
