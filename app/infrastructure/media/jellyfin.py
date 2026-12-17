"""Jellyfin: POST /Library/Refresh з ключем API."""

import asyncio
import http.client
import logging
import urllib.error
import urllib.request
from pathlib import PurePosixPath
from typing import Any

from application.ports.library import MediaServerUnavailable
from infrastructure.media.http import RequestFailed, get_json

logger = logging.getLogger(__name__)


class Jellyfin:
    def __init__(self, *, base_url: str, api_key: str, timeout: float = 10) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    async def refresh(self) -> None:
        if not self._api_key:
            raise MediaServerUnavailable("Ключ Jellyfin не задано")
        await asyncio.to_thread(self._refresh)

    async def is_playing(self, filename: str) -> bool:
        if not self._api_key:
            raise MediaServerUnavailable("Ключ Jellyfin не задано")
        sessions = await asyncio.to_thread(self._sessions)
        try:
            playing = [s["NowPlayingItem"] for s in sessions if s.get("NowPlayingItem")]
            return any(
                PurePosixPath(item.get("Path") or "").name == filename
                for item in playing
            )
        except (TypeError, AttributeError) as error:
            logger.warning("Jellyfin не відповідає: %s", type(error).__name__)
            raise MediaServerUnavailable("Jellyfin не відповідає") from None

    def _sessions(self) -> list[Any]:
        try:
            answer = get_json(
                "Jellyfin",
                f"{self._base_url}/Sessions",
                headers=self._headers(),
                timeout=self._timeout,
            )
        except RequestFailed:
            raise MediaServerUnavailable("Jellyfin не відповідає") from None
        if not isinstance(answer, list):
            raise MediaServerUnavailable("Jellyfin не відповідає")
        return answer

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f'MediaBrowser Token="{self._api_key}"'}

    def _refresh(self) -> None:
        request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
            f"{self._base_url}/Library/Refresh",
            data=b"",
            headers=self._headers(),
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout):  # noqa: S310
                return
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code}"
        except (OSError, http.client.HTTPException) as error:
            reason = type(error).__name__
        logger.warning("Jellyfin не відповідає: %s", reason)
        raise MediaServerUnavailable("Jellyfin не відповідає")
