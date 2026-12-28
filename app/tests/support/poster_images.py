"""Фейковий Jellyfin для крапки на постері: картинки предметів, відтворення й збої."""

from collections.abc import Collection
from dataclasses import dataclass, field

from application.ports.dots import Poster
from application.ports.library import MediaServerUnavailable


@dataclass
class FakePosterImages:
    posters: dict[str, tuple[bytes, str] | None] = field(
        default_factory=dict
    )  # id → (дані, тип)
    versions: dict[str, int] = field(
        default_factory=dict
    )  # id → скільки разів міняли картинку
    now_playing: set[str] = field(default_factory=set)
    down: bool = False
    writes: list[tuple[str, bytes]] = field(default_factory=list)

    def _check(self) -> None:
        if self.down:
            raise MediaServerUnavailable("Jellyfin не відповідає")

    def put(
        self, item_id: str, data: bytes | None, content_type: str = "image/png"
    ) -> None:
        """Картинку поклав сам Jellyfin чи людина в ньому (не slate)."""
        self.posters[item_id] = None if data is None else (data, content_type)
        self.versions[item_id] = self.versions.get(item_id, 0) + 1

    def _tag(self, item_id: str) -> str | None:
        return None if self.posters[item_id] is None else f"v{self.versions[item_id]}"

    async def tags(self, item_ids: Collection[str]) -> dict[str, str | None]:
        self._check()
        return {i: self._tag(i) for i in item_ids if i in self.posters}

    async def read(self, item_id: str) -> Poster | None:
        self._check()
        stored = self.posters.get(item_id)
        if stored is None:
            return None
        return Poster(
            tag=f"v{self.versions[item_id]}", data=stored[0], content_type=stored[1]
        )

    async def write(self, item_id: str, data: bytes, content_type: str) -> str:
        self._check()
        if item_id not in self.posters:
            raise MediaServerUnavailable("Jellyfin не відповідає")
        self.put(item_id, data, content_type)
        self.writes.append((item_id, data))
        return f"v{self.versions[item_id]}"

    async def playing(self) -> set[str]:
        self._check()
        return set(self.now_playing)
