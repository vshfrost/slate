"""Порт відтворення: де тайтл у Jellyfin і чи потрібне перекодування для браузера."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Found:
    """`link_id` — предмет для посилання (фільм чи серіал); `probe_id` — що питати про перекодування (фільм чи серія)."""

    link_id: str
    probe_id: str | None


@dataclass(frozen=True, slots=True)
class Transcoding:
    """`needed` `None` — перевірити не вдалося; `reasons` — коди причин Jellyfin."""

    needed: bool | None
    reasons: tuple[str, ...] = ()


class Playback(Protocol):
    async def find(
        self, *, tmdb_id: int | None, info_hash: str, folder: str | None = None
    ) -> Found | None:
        """Предмет Jellyfin цієї роздачі; `None` — Jellyfin його ще не бачить.

        `folder` — ім'я теки чи файлу скачаної роздачі: шлях предмета має містити його як частину.

        Raises: MediaServerUnavailable: Jellyfin не відповів.
        """
        ...

    async def transcoding(self, item_id: str) -> Transcoding:
        """Чи перекодує Jellyfin для браузера; збій дає `needed=None`."""
        ...
