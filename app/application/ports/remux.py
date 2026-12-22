"""Порти авторемуксу: файли скачування з ffmpeg і стан ремуксу торента."""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Protocol

from application.ports.unit_of_work import UnitOfWork
from application.ports.viewing import ViewingRepository
from domain.releases.remux import RemuxState


class RemuxFailed(Exception):
    """Файл не вдалося знайти, переписати чи замінити; оригінал цілий. Текст без шляхів."""


class MediaFiles(Protocol):
    async def videos(self, content_path: str) -> list[tuple[str, int]]:
        """(шлях, байт) відеофайлів торента; шлях поза текою скачувань — `RemuxFailed`."""
        ...

    async def free_space(self, path: str) -> int: ...

    def has_dovi_tool(self) -> bool: ...

    async def remux(self, path: str) -> str:
        """Переписує доріжки без перекодування в тимчасовий файл поруч; повертає його шлях."""
        ...

    async def convert_dv(self, path: str, frame_rate: str) -> str:
        """Те саме з Dolby Vision P7 → P8.1."""
        ...

    async def replace(self, temporary: str, path: str) -> None:
        """Атомарно ставить тимчасовий файл на місце оригіналу."""
        ...

    async def discard(self, temporary: str) -> None:
        """Прибирає тимчасовий файл; його вже нема — не помилка."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Remux:
    info_hash: str
    state: RemuxState
    note: str = ""  # чому відкладено чи не вдалося
    attempts: int = 0  # запусків задачі, що не дійшли до висновку
    told: str = ""  # про що людині вже сказано


class RemuxRepository(Protocol):
    async def get(self, info_hash: str) -> Remux | None: ...

    async def save(self, remux: Remux) -> None: ...

    async def of(self, info_hashes: Collection[str]) -> dict[str, Remux]: ...


class RemuxUnitOfWork(UnitOfWork, Protocol):
    @property
    def remuxes(self) -> RemuxRepository: ...

    @property
    def viewing(self) -> ViewingRepository: ...
