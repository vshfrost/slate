"""«Відтворити» на картці: де тайтл у Jellyfin і чи потрібне перекодування."""

from dataclasses import dataclass
from typing import Literal

from application.board.title import BuildTitle
from application.ports.playback import Playback

State = Literal["ready", "not_on_tv", "not_seen", "jellyfin_down"]
Transcode = Literal["no", "yes", "unknown"]


@dataclass(frozen=True, slots=True)
class Play:
    state: State
    url: str | None
    transcode: Transcode
    reasons: list[str]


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
        raise NotImplementedError
