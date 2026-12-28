"""Jellyfin для кнопки «Відтворити»: id тайтла за роздачею й `PlaybackInfo` з профілем браузера (docs/jellyfin-play.md)."""

import asyncio
import logging
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from application.ports.library import MediaServerUnavailable
from application.ports.playback import Found, Transcoding
from domain.releases.library import links_to
from infrastructure.media.http import RequestFailed, get_json, post_json
from infrastructure.media.jellyfin_browser_profile import PROFILE

logger = logging.getLogger(__name__)

_PAGE = 500
_USER = "tv"  # користувач, якого створює `slate setup`


def _in_folder(path: str, folder: str | None) -> bool:
    """Чи шлях файлу веде крізь теку (чи сам файл) скачаної роздачі."""
    return bool(folder) and folder in path.replace("\\", "/").split("/")


class JellyfinPlayback:
    def __init__(self, *, base_url: str, api_key: str, timeout: float = 10) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    async def find(
        self, *, tmdb_id: int | None, info_hash: str, folder: str | None = None
    ) -> Found | None:
        if not self._api_key:
            raise MediaServerUnavailable("Ключ Jellyfin не задано")
        try:
            return await asyncio.to_thread(self._find, tmdb_id, info_hash, folder)
        except RequestFailed:
            raise MediaServerUnavailable("Jellyfin не відповідає") from None

    async def transcoding(self, item_id: str) -> Transcoding:
        try:
            return await asyncio.to_thread(self._transcoding, item_id)
        except RequestFailed, KeyError, TypeError, ValueError, AttributeError:
            logger.warning("Jellyfin не сказав, чи потрібне перекодування")
            return Transcoding(needed=None)

    def _find(
        self, tmdb_id: int | None, info_hash: str, folder: str | None = None
    ) -> Found | None:
        # `.strm` для Jellyfin — віддалений файл: шлях його джерела — адреса потоку з hash торента.
        for item in self._items("Movie,Episode", "MediaSources"):
            sources = item.get("MediaSources") or []
            if any(
                links_to(str(s.get("Path") or ""), info_hash)
                or _in_folder(str(s.get("Path") or ""), folder)
                for s in sources
            ):
                series = item.get("SeriesId")
                return Found(str(series or item["Id"]), str(item["Id"]))
        if tmdb_id is None:
            return None
        for item in self._items("Movie,Series", "ProviderIds"):
            if str((item.get("ProviderIds") or {}).get("Tmdb")) != str(tmdb_id):
                continue
            if item.get("Type") == "Series":
                return Found(str(item["Id"]), self._first_episode(str(item["Id"])))
            return Found(str(item["Id"]), str(item["Id"]))
        return None

    def _items(self, types: str, fields: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        while True:
            query = urlencode(
                {
                    "Recursive": "true",
                    "IncludeItemTypes": types,
                    "Fields": f"{fields},ProviderIds,SeriesId",
                    "StartIndex": len(found),
                    "Limit": _PAGE,
                    "EnableTotalRecordCount": "false",
                }
            )
            page = self._get(f"/Items?{query}").get("Items") or []
            found += page
            if len(page) < _PAGE:
                return found

    def _first_episode(self, series_id: str) -> str | None:
        try:
            episodes = self._get(f"/Shows/{series_id}/Episodes?Limit=1").get("Items")
            return str(episodes[0]["Id"]) if episodes else None
        except RequestFailed, KeyError, TypeError, IndexError:
            return None

    def _transcoding(self, item_id: str) -> Transcoding:
        user = self._user()
        path = f"/Items/{item_id}/PlaybackInfo?UserId={user}"
        body: dict[str, Any] = {
            "DeviceProfile": PROFILE,
            "IsPlayback": False,
            "AutoOpenLiveStream": False,
            "MaxStreamingBitrate": 2147483647,
        }
        first = self._post(path, body)
        source = (first.get("MediaSources") or [None])[0]
        if source is None:
            return Transcoding(needed=None)
        # Без номера звукової доріжки Jellyfin відповідає «прямо» й для TrueHD чи DTS у H.264.
        index = source.get("DefaultAudioStreamIndex")
        if index is not None:
            source = (
                self._post(path, {**body, "AudioStreamIndex": index}).get(
                    "MediaSources"
                )
                or [None]
            )[0]
        if source is None:
            return Transcoding(needed=None)
        if source.get("SupportsDirectPlay") or source.get("SupportsDirectStream"):
            return Transcoding(needed=False)
        url = source.get("TranscodingUrl")
        if not url:
            return Transcoding(needed=None)
        reasons = parse_qs(urlsplit(url).query).get("TranscodeReasons", [""])[0]
        return Transcoding(
            needed=True, reasons=tuple(r for r in reasons.split(",") if r)
        )

    def _user(self) -> str:
        users = self._get("/Users")
        named = next((u for u in users if u.get("Name") == _USER), None)
        return str((named or users[0])["Id"])

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f'MediaBrowser Token="{self._api_key}"'}

    def _get(self, path: str) -> Any:
        return get_json(
            "Jellyfin",
            self._base_url + path,
            headers=self._headers(),
            timeout=self._timeout,
        )

    def _post(self, path: str, body: Any) -> dict[str, Any]:
        answer: dict[str, Any] = post_json(
            "Jellyfin",
            self._base_url + path,
            body,
            headers=self._headers(),
            timeout=self._timeout,
        )
        return answer
