"""Jellyfin: POST /Library/Refresh з ключем API."""

import asyncio
import http.client
import logging
import urllib.error
import urllib.request

from application.ports.library import MediaServerUnavailable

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

    def _refresh(self) -> None:
        request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
            f"{self._base_url}/Library/Refresh",
            data=b"",
            headers={"Authorization": f'MediaBrowser Token="{self._api_key}"'},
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
