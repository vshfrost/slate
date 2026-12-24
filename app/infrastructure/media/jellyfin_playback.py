"""Jellyfin для кнопки «Відтворити»: id тайтла за роздачею й `PlaybackInfo` з профілем браузера (docs/jellyfin-play.md)."""

from application.ports.playback import Found, Transcoding


class JellyfinPlayback:
    def __init__(self, *, base_url: str, api_key: str, timeout: float = 10) -> None:
        self._base_url = base_url
        self._api_key = api_key
        self._timeout = timeout

    async def find(self, *, tmdb_id: int | None, info_hash: str) -> Found | None:
        raise NotImplementedError

    async def transcoding(self, item_id: str) -> Transcoding:
        raise NotImplementedError
