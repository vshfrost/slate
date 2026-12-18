"""Порти `slate update`: канал релізів, теки версій і сервіси. Реалізує infrastructure; тести — фейки."""

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol


class ReleaseNotFound(Exception):
    """У релізах такої версії нема."""


class InstallFailed(Exception):
    """Архів не вдалося розпакувати чи поставити."""


class MigrationFailed(Exception):
    """Міграції нової версії не пройшли."""


class RestartFailed(Exception):
    """Сервіси не перезапустилися."""


@dataclass(frozen=True)
class Download:
    path: str  # завантажений архів
    sha256: str  # сума з SHA256SUMS релізу


class ReleaseFeed(Protocol):
    def latest(self) -> str:
        """Остання версія релізу, наприклад `0.3.0` чи `0.3.0rc1`."""
        ...

    def download(self, version: str) -> AbstractContextManager[Download]:
        """Завантажує архів і суму; файл живе, поки відкритий контекст. Нема версії — `ReleaseNotFound`."""
        ...


class ReleaseStore(Protocol):
    def active(self) -> str | None:
        """Версія, на яку вказує `current`; `None`, якщо slate не встановлено."""
        ...

    def installed(self) -> list[str]:
        """Версії в `releases/` за зростанням."""
        ...

    def checksum(self, path: str) -> str:
        """SHA-256 файлу, шістнадцятковий рядок."""
        ...

    def install(self, version: str, archive: str) -> None:
        """Ставить версію поруч з іншими, не перемикаючи `current`. Збій — `InstallFailed`, напівготової теки не лишає."""
        ...

    def activate(self, version: str) -> None:
        """Атомарно перемикає `current` на версію."""
        ...

    def remove(self, version: str) -> None: ...


class Services(Protocol):
    def migrate(self) -> None:
        """Міграції активної версії. Не пройшли — `MigrationFailed`."""
        ...

    def restart(self) -> None:
        """Перезапускає сервіси slate на активній версії."""
        ...
