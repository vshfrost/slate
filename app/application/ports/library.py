"""Порти бібліотеки: тека `.strm` і медіасервер (Jellyfin)."""

from collections.abc import Sequence
from typing import Protocol


class LibraryUnavailable(Exception):
    """Не вдалося записати в теку `.strm`. Текст без шляхів."""


class MediaServerUnavailable(Exception):
    """Jellyfin не відповів. Текст без адрес і ключів."""


class StrmLibrary(Protocol):
    async def write(
        self,
        files: Sequence[tuple[tuple[str, ...], str]],
        *,
        replacing: Sequence[tuple[str, ...]] = (),
    ) -> dict[tuple[str, ...], str]:
        """(сегменти шляху, вміст). Пишуться всі або жоден; наявні файли замінюються.

        `replacing` — теки (сегменти від кореня), де лишається лише новий вміст: `.strm`, яких нема серед `files`,
        прибираються тим самим «все або нічого». Повертає, що було в цих теках до запису: шлях → hash торента.
        """
        ...

    async def in_use(self, info_hash: str) -> bool:
        """Чи веде якийсь `.strm` на торент."""
        ...

    async def remove(self, info_hash: str) -> int:
        """Прибирає `.strm` цього торента й спорожнілі теки творів; повертає кількість файлів."""
        ...

    async def entries(self, info_hash: str) -> list[tuple[str, ...]]:
        """Шляхи `.strm` (сегменти від кореня), що ведуть на цей торент."""
        ...

    async def read(
        self, paths: Sequence[tuple[str, ...]]
    ) -> dict[tuple[str, ...], str]:
        """Вміст цих `.strm` (шлях від кореня → вміст): знімок, за яким заміну можна скасувати."""
        ...

    async def remove_entries(self, paths: Sequence[tuple[str, ...]]) -> int:
        """Прибирає саме ці `.strm` і спорожнілі теки творів; повертає кількість файлів."""
        ...


class DownloadsFolder(Protocol):
    async def keep_scanned(self) -> None:
        """Лишає мітку в непорожніх `movies/` і `shows/`: порожню теку Jellyfin пропускає."""
        ...

    async def remove_files(self, content_path: str) -> None:
        """Видаляє файл чи теку торента (шлях очима qBittorrent) лише всередині `movies/` і `shows/`.

        Інше чи шлях, якого нема, — `LibraryUnavailable`.
        """
        ...


class MediaServer(Protocol):
    async def refresh(self) -> None:
        """Просить перечитати бібліотеки."""
        ...

    async def is_playing(self, filename: str) -> bool:
        """Чи відкритий зараз у когось файл з таким іменем (пауза теж рахується)."""
        ...
