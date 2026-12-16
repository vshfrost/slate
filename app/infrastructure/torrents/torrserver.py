"""TorrServer: POST /torrents, POST /torrent/upload, GET /stream (список файлів і потік)."""

import asyncio
import http.client
import json
import logging
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlencode

from application.ports.torrents import (
    TorrentFile,
    TorrentSource,
    TorrentsUnavailable,
)
from infrastructure.torrents.torrent_file import load_source

logger = logging.getLogger(__name__)

_CALL_TIMEOUT = 10.0
_POLL = 2.0  # с між запитами списку файлів
_BOUNDARY = "slate-torrent-upload"
_MAX_BODY = 20 * 1024 * 1024


class TorrServer:
    def __init__(self, *, base_url: str, prowlarr_url: str, api_key: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._prowlarr_url = prowlarr_url
        self._api_key = api_key

    async def listed(self) -> dict[str, str]:
        answer = await self._torrents({"action": "list"}, _CALL_TIMEOUT / 2)
        if not isinstance(answer, list):
            raise TorrentsUnavailable("TorrServer відповів не списком")
        return {
            str(t["hash"]).lower(): str(t.get("title") or "")
            for t in answer
            if isinstance(t, dict) and t.get("hash")
        }

    async def load(self, link: str, within: float) -> TorrentSource:
        return await asyncio.to_thread(
            load_source,
            link,
            prowlarr_url=self._prowlarr_url,
            api_key=self._api_key,
            timeout=min(within, _CALL_TIMEOUT),
        )

    async def add(
        self, source: TorrentSource, title: str, within: float, *, keep: bool = False
    ) -> None:
        timeout = min(within, _CALL_TIMEOUT)
        if source.content is None:
            body = {
                "action": "add",
                "link": source.link,
                "title": title,
                "save_to_db": False,
            }
            await self._torrents(body, timeout)
            return
        # Поля `save` нема навмисно: TorrServer зберігає торент у базу за самою його наявністю.
        head = (
            f"--{_BOUNDARY}\r\n"
            f'Content-Disposition: form-data; name="title"\r\n\r\n{title}\r\n'
            f"--{_BOUNDARY}\r\n"
            'Content-Disposition: form-data; name="file"; filename="release.torrent"\r\n'
            "Content-Type: application/x-bittorrent\r\n\r\n"
        ).encode()
        await asyncio.to_thread(
            self._call,
            "/torrent/upload",
            head + source.content + f"\r\n--{_BOUNDARY}--\r\n".encode(),
            f"multipart/form-data; boundary={_BOUNDARY}",
            timeout=timeout,
        )

    async def files(self, info_hash: str, within: float) -> list[TorrentFile]:
        # Саме /stream?stat: він активує торент і чекає метадані. `get` для торента, що лежить
        # у базі TorrServer неактивним, віддає порожній список.
        url = f"/stream?{urlencode({'link': info_hash})}&stat"
        deadline = time.monotonic() + within
        while (left := deadline - time.monotonic()) > 0:
            payload = await asyncio.to_thread(self._call, url, timeout=left)
            view = _json(payload)
            stats = view.get("file_stats") if isinstance(view, dict) else None
            files = [
                TorrentFile(f["id"], int(f.get("length") or 0))
                for f in stats or []
                if isinstance(f, dict) and isinstance(f.get("id"), int)
            ]
            if files:
                return files
            await asyncio.sleep(min(_POLL, max(0.0, deadline - time.monotonic())))
        return []

    async def remove(self, info_hash: str) -> None:
        body = json.dumps({"action": "rem", "hash": info_hash}).encode()
        # Відповідь на rem порожня.
        await asyncio.to_thread(
            self._call, "/torrents", body, "application/json", timeout=_CALL_TIMEOUT
        )

    def stream_url(self, info_hash: str, file_id: int) -> str:
        query = urlencode({"link": info_hash, "index": file_id, "play": ""})
        return f"{self._base_url}/stream?{query}"

    async def preload(self, info_hash: str, file_id: int) -> None:
        return None

    async def peak_speed(self, info_hash: str, within: float) -> float | None:
        return None

    async def _torrents(self, body: dict[str, Any], within: float) -> Any:
        payload = await asyncio.to_thread(
            self._call,
            "/torrents",
            json.dumps(body).encode(),
            "application/json",
            timeout=within,
        )
        return _json(payload)

    def _call(
        self,
        path: str,
        data: bytes | None = None,
        content_type: str = "",
        *,
        timeout: float,
    ) -> bytes:
        """POST з тілом `data`, без нього — GET."""
        request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
            self._base_url + path,
            data=data,
            headers={"Content-Type": content_type} if content_type else {},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
                return bytes(response.read(_MAX_BODY))
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code}"
        except (OSError, http.client.HTTPException) as error:
            reason = type(error).__name__
        logger.warning("TorrServer не відповідає: %s", reason)
        raise TorrentsUnavailable("TorrServer не відповідає")


def _json(payload: bytes) -> Any:
    try:
        return json.loads(payload)
    except ValueError:
        raise TorrentsUnavailable("TorrServer відповів не JSON") from None
