"""Прогрес торентів qBittorrent: вхід і GET /api/v2/torrents/info."""

import asyncio
import http.client
import json
import logging
import urllib.error
import urllib.request
from urllib.parse import urlencode

from application.ports.torrents import TorrentsUnavailable

logger = logging.getLogger(__name__)

_TIMEOUT = 5.0  # повільний qBittorrent не гальмує пошук і картку


class QBittorrentDownloads:
    def __init__(self, *, base_url: str, user: str, password: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._user = user
        self._password = password

    async def progress(self) -> dict[str, float]:
        if not self._password:
            raise TorrentsUnavailable("Пароль qBittorrent не задано")
        return await asyncio.to_thread(self._progress)

    def _progress(self) -> dict[str, float]:
        login = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
            f"{self._base_url}/api/v2/auth/login",
            data=urlencode(
                {"username": self._user, "password": self._password}
            ).encode(),
            headers={"Referer": self._base_url},
        )
        try:
            with urllib.request.urlopen(login, timeout=_TIMEOUT) as response:  # noqa: S310
                cookie = response.headers.get("Set-Cookie", "").partition(";")[0]
            if not cookie:
                raise TorrentsUnavailable("qBittorrent відхилив вхід")
            info = urllib.request.Request(  # noqa: S310
                f"{self._base_url}/api/v2/torrents/info", headers={"Cookie": cookie}
            )
            with urllib.request.urlopen(info, timeout=_TIMEOUT) as response:  # noqa: S310
                torrents = json.loads(response.read())
            return {
                str(t["hash"]).lower(): float(t.get("progress") or 0) for t in torrents
            }
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code}"
        except (
            OSError,
            http.client.HTTPException,
            ValueError,
            TypeError,
            KeyError,
        ) as error:
            reason = type(error).__name__
        logger.warning("qBittorrent не відповідає: %s", reason)
        raise TorrentsUnavailable("qBittorrent не відповідає") from None
