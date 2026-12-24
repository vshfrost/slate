"""«Відтворити» на картці: де тайтл у Jellyfin і чи потрібне перекодування."""

from dataclasses import dataclass, field
from typing import Literal

from application.board.title import BuildTitle
from application.ports.library import MediaServerUnavailable
from application.ports.playback import Playback, Transcoding
from domain.releases.transcode import reason_texts
from domain.shared.errors import NotFound

State = Literal["ready", "not_on_tv", "not_seen", "jellyfin_down"]
Transcode = Literal["no", "yes", "unknown"]


@dataclass(frozen=True, slots=True)
class Play:
    state: State
    url: str | None = None  # сторінка тайтла у Jellyfin; лише для `ready`
    transcode: Transcode = "unknown"
    reasons: list[str] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class BuildPlay:
    title: BuildTitle
    playback: Playback

    async def execute(
        self, title_id: str, release_id: str, *, jellyfin_url: str
    ) -> Play:
        """`jellyfin_url` — адреса Jellyfin, за якою людина відкриває його у своєму браузері.

        Raises: NotFound: тайтла чи роздачі нема.
        """
        card = await self.title.execute(title_id)
        release = next((r for r in card.releases if r.id == release_id), None)
        if release is None:
            raise NotFound("Роздачі нема")
        if not card.item.available:
            # Ще качається — готового файлу нема, тож Jellyfin питати нема про що.
            return Play("not_on_tv" if card.item.downloading is None else "not_seen")
        try:
            found = await self.playback.find(
                tmdb_id=card.tmdb_id, info_hash=release.hash
            )
        except MediaServerUnavailable:
            return Play("jellyfin_down")
        if found is None:
            return Play("not_seen")
        url = f"{jellyfin_url.rstrip('/')}/web/#/details?id={found.link_id}"
        if found.probe_id is None:
            return Play("ready", url)
        return _ready(url, await self.playback.transcoding(found.probe_id))


def _ready(url: str, verdict: Transcoding) -> Play:
    if verdict.needed is None:
        return Play("ready", url)
    if not verdict.needed:
        return Play("ready", url, "no")
    return Play("ready", url, "yes", reason_texts(verdict.reasons))
