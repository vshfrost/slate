"""Фейковий Jellyfin для крапки на постері: картинки предметів, серії серіалів, відтворення й збої."""

from collections.abc import Collection
from dataclasses import dataclass, field

from application.ports.dots import Poster
from application.ports.library import MediaServerUnavailable


@dataclass
class FakePosterImages:
    # Картинки: `Primary` — за id предмета, інші (`Thumb`) — за `id/Thumb`; предмет є, поки є його `Primary`.
    posters: dict[str, tuple[bytes, str] | None] = field(
        default_factory=dict
    )  # ключ → (дані, тип)
    episodes: dict[str, dict[str, str]] = field(
        default_factory=dict
    )  # id серіалу → (шлях `.strm` → id серії)
    versions: dict[str, int] = field(
        default_factory=dict
    )  # id → скільки разів міняли картинку
    now_playing: set[str] = field(default_factory=set)
    down: bool = False
    writes: list[tuple[str, bytes]] = field(default_factory=list)

    def _check(self) -> None:
        if self.down:
            raise MediaServerUnavailable("Jellyfin не відповідає")

    @staticmethod
    def key(item_id: str, image: str = "Primary") -> str:
        return item_id if image == "Primary" else f"{item_id}/{image}"

    def put(
        self,
        item_id: str,
        data: bytes | None,
        content_type: str = "image/png",
        image: str = "Primary",
    ) -> None:
        """Картинку поклав сам Jellyfin чи людина в ньому (не slate)."""
        key = self.key(item_id, image)
        self.posters[key] = None if data is None else (data, content_type)
        self.versions[key] = self.versions.get(key, 0) + 1
        self.posters.setdefault(item_id, None)

    def _tag(self, key: str) -> str | None:
        return None if self.posters.get(key) is None else f"v{self.versions[key]}"

    async def tags(
        self, item_ids: Collection[str], image: str = "Primary"
    ) -> dict[str, str | None]:
        self._check()
        return {i: self._tag(self.key(i, image)) for i in item_ids if i in self.posters}

    async def read(self, item_id: str, image: str = "Primary") -> Poster | None:
        self._check()
        key = self.key(item_id, image)
        stored = self.posters.get(key)
        if stored is None:
            return None
        return Poster(
            tag=f"v{self.versions[key]}", data=stored[0], content_type=stored[1]
        )

    async def write(
        self, item_id: str, data: bytes, content_type: str, image: str = "Primary"
    ) -> str:
        self._check()
        if item_id not in self.posters:
            raise MediaServerUnavailable("Jellyfin не відповідає")
        self.put(item_id, data, content_type, image)
        key = self.key(item_id, image)
        self.writes.append((key, data))
        return f"v{self.versions[key]}"

    async def episodes_of(
        self, series_id: str, paths: Collection[str]
    ) -> dict[str, str]:
        self._check()
        known = self.episodes.get(series_id, {})
        return {path: known[path] for path in paths if path in known}

    async def playing(self) -> set[str]:
        self._check()
        return set(self.now_playing)
