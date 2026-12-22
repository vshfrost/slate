"""Порти бібліотеки: тека `.strm` і медіасервер (Jellyfin)."""

from collections.abc import Sequence
from typing import Protocol


class LibraryUnavailable(Exception):
    """Не вдалося записати в теку `.strm`. Текст без шляхів."""


class MediaServerUnavailable(Exception):
    """Jellyfin не відповів. Текст без адрес і ключів."""


class StrmLibrary(Protocol):
    async def write(self, files: Sequence[tuple[tuple[str, ...], str]]) -> None:
        """(сегменти шляху, вміст). Пишуться всі або жоден; наявні файли замінюються."""
        ...

    async def remove(self, info_hash: str) -> int:
        """Прибирає `.strm` цього торента й спорожнілі теки творів; повертає кількість файлів."""
        ...


class DownloadsFolder(Protocol):
    async def keep_scanned(self) -> None:
        """Лишає мітку в непорожніх `movies/` і `shows/`: порожню теку Jellyfin пропускає."""
        ...


class MediaServer(Protocol):
    async def refresh(self) -> None:
        """Просить перечитати бібліотеки."""
        ...

    async def is_playing(self, filename: str) -> bool:
        """Чи відкритий зараз у когось файл з таким іменем (пауза теж рахується)."""
        ...
