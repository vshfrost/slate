"""Фейковий Jellyfin для кнопки «Відтворити»: що він бачить і що каже про перекодування."""

from dataclasses import dataclass, field

from application.ports.library import MediaServerUnavailable
from application.ports.playback import Found, Transcoding


@dataclass
class FakePlayback:
    seen: dict[str, Found] = field(default_factory=dict)  # hash → предмет
    verdicts: dict[str, Transcoding] = field(
        default_factory=dict
    )  # probe_id → відповідь
    down: bool = False
    finds: list[tuple[int | None, str]] = field(default_factory=list)  # (tmdb_id, hash)
    probed: list[str] = field(default_factory=list)
    by_tmdb: dict[int, Found] = field(
        default_factory=dict
    )  # TMDB id → предмет (як справжній Jellyfin: стара версія того ж твору)
    folders: dict[str, Found] = field(default_factory=dict)  # тека скачаного → предмет

    async def find(
        self, *, tmdb_id: int | None, info_hash: str, folder: str | None = None
    ) -> Found | None:
        self.finds.append((tmdb_id, info_hash))
        if self.down:
            raise MediaServerUnavailable("Jellyfin не відповідає")
        if info_hash in self.seen:
            return self.seen[info_hash]
        if folder is not None and folder in self.folders:
            return self.folders[folder]
        return self.by_tmdb.get(tmdb_id) if tmdb_id is not None else None

    async def transcoding(self, item_id: str) -> Transcoding:
        self.probed.append(item_id)
        return self.verdicts.get(item_id, Transcoding(needed=None))
