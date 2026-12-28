"""TorrServer: POST /torrents, POST /torrent/upload, POST /viewed, GET /stream (список файлів і потік)."""

import asyncio
import contextlib
import http
import http.client
import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from application.ports.legacy import SavedTorrent
from application.ports.torrent_files import STORED_LINK
from application.ports.torrents import (
    TorrentFile,
    TorrentSource,
    TorrentsUnavailable,
)
from infrastructure.torrents.torrent_file import info_hash_of, load_source

logger = logging.getLogger(__name__)

_CALL_TIMEOUT = 10.0
_POLL = 2.0  # с між запитами списку файлів
_SPEED_POLL = 1.0  # с між замірами швидкості
_PRELOAD_WAIT = 1.0
_BOUNDARY = "slate-torrent-upload"
_MAX_BODY = 20 * 1024 * 1024


class _NotFound(TorrentsUnavailable):
    """TorrServer відповів 404."""


class TorrServer:
    def __init__(
        self,
        *,
        base_url: str,
        prowlarr_url: str,
        api_key: str,
        # Вміст `.torrent`, який slate зберіг сам: лінк `slate-file:<id>` читається звідси.
        stored: Callable[[str], Awaitable[bytes | None]] | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._prowlarr_url = prowlarr_url
        self._api_key = api_key
        self._stored = stored

    async def listed(self) -> dict[str, str]:
        answer = await self._torrents({"action": "list"}, _CALL_TIMEOUT / 2)
        if not isinstance(answer, list):
            raise TorrentsUnavailable("TorrServer відповів не списком")
        return {
            str(t["hash"]).lower(): str(t.get("title") or "")
            for t in answer
            if isinstance(t, dict) and t.get("hash")
        }

    async def saved(self) -> list[SavedTorrent]:
        """Торенти з тим, що зберегла база: для перенесення зі старого TorrServer."""
        answer = await self._torrents({"action": "list"}, _CALL_TIMEOUT)
        if not isinstance(answer, list):
            raise TorrentsUnavailable("TorrServer відповів не списком")
        return [
            SavedTorrent(
                info_hash=str(t["hash"]).lower(),
                title=str(t.get("title") or ""),
                poster=str(t.get("poster") or ""),
                size=int(t.get("torrent_size") or 0),
                added_at=datetime.fromtimestamp(t["timestamp"], UTC)
                if t.get("timestamp")
                else None,
            )
            for t in answer
            if isinstance(t, dict) and t.get("hash")
        ]

    async def load(self, link: str, within: float) -> TorrentSource:
        if link.startswith(STORED_LINK):
            content = None if self._stored is None else await self._stored(link)
            if content is None:
                raise TorrentsUnavailable("файл .torrent уже прибрано")
            return TorrentSource(
                info_hash=info_hash_of(content), link=link, content=content
            )
        try:
            return await asyncio.to_thread(
                load_source,
                link,
                prowlarr_url=self._prowlarr_url,
                api_key=self._api_key,
                timeout=min(within, _CALL_TIMEOUT),
            )
        except TorrentsUnavailable as error:
            # Текст без адрес і ключів.
            logger.warning("Роздачу не прочитано: %s", error)
            raise

    async def add(
        self, source: TorrentSource, title: str, within: float, *, keep: bool = False
    ) -> None:
        timeout = min(within, _CALL_TIMEOUT)
        title = " ".join(title.split())  # перенос рядка зламав би multipart
        if source.content is None:
            body = {
                "action": "add",
                "link": source.link,
                "title": title,
                "save_to_db": keep,
            }
            await self._torrents(body, timeout)
            return
        # TorrServer зберігає торент у базу за самою наявністю поля `save`: без `keep` його нема.
        save = (
            f'--{_BOUNDARY}\r\nContent-Disposition: form-data; name="save"\r\n\r\ntrue\r\n'
            if keep
            else ""
        )
        head = (
            f"{save}"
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
            try:
                payload = await asyncio.to_thread(self._call, url, timeout=left)
                view = _json(payload)
            except TorrentsUnavailable:
                # Без метаданих TorrServer тримає цей запит відкритим: тайм-аут — це «ще нема».
                view = None
            stats = view.get("file_stats") if isinstance(view, dict) else None
            files = [
                TorrentFile(
                    f["id"], int(f.get("length") or 0), str(f.get("path") or "")
                )
                for f in stats or []
                if isinstance(f, dict) and isinstance(f.get("id"), int)
            ]
            if files:
                return files
            await asyncio.sleep(min(_POLL, max(0.0, deadline - time.monotonic())))
        return []

    async def peers(self, info_hash: str) -> int:
        # Не /stream?stat: без метаданих він висить, а `get` відповідає одразу.
        view = await self._torrents({"action": "get", "hash": info_hash}, _CALL_TIMEOUT)
        if not isinstance(view, dict):
            # Не знаємо, чи є піри: вважаємо, що є.
            return 1
        # `total_peers` рахує й напіввідкриті з'єднання DHT, у мертвої роздачі він теж > 0.
        # Живих пірів показує `active_peers`: у мертвої його нема (null).
        found = view.get("active_peers")
        return found if isinstance(found, int) else 0

    async def remove(self, info_hash: str) -> None:
        body = json.dumps({"action": "rem", "hash": info_hash}).encode()
        # Відповідь на rem порожня.
        await asyncio.to_thread(
            self._call, "/torrents", body, "application/json", timeout=_CALL_TIMEOUT
        )

    def stream_url(self, info_hash: str, file_id: int) -> str:
        query = urlencode({"link": info_hash, "index": file_id, "play": ""})
        return f"{self._base_url}/stream?{query}"

    async def viewed(self, info_hash: str) -> set[int]:
        answer = await self._viewed({"action": "list", "hash": info_hash})
        # Без жодної позначки TorrServer віддає null.
        marks = _json(answer) or [] if answer.strip() else []
        if not isinstance(marks, list):
            raise TorrentsUnavailable("TorrServer відповів не списком")
        return {
            m["file_index"]
            for m in marks
            if isinstance(m, dict) and isinstance(m.get("file_index"), int)
        }

    async def mark_viewed(self, info_hash: str, file_id: int) -> None:
        await self._viewed({"action": "set", "hash": info_hash, "file_index": file_id})

    async def rename(self, info_hash: str, title: str) -> None:
        # `set` замінює всі поля: постер і решту беремо з самого торента.
        current = await self._torrents(
            {"action": "get", "hash": info_hash}, _CALL_TIMEOUT
        )
        kept = current if isinstance(current, dict) else {}
        body = {
            "action": "set",
            "hash": info_hash,
            "title": title,
            **{k: kept[k] for k in ("poster", "data", "category") if kept.get(k)},
        }
        await asyncio.to_thread(
            self._call,
            "/torrents",
            json.dumps(body).encode(),
            "application/json",
            timeout=_CALL_TIMEOUT,
        )

    async def _viewed(self, body: dict[str, Any]) -> bytes:
        return await asyncio.to_thread(
            self._call,
            "/viewed",
            json.dumps(body).encode(),
            "application/json",
            timeout=_CALL_TIMEOUT,
        )

    async def preload(self, info_hash: str, file_id: int) -> None:
        # TorrServer відповідає лише після прогріву, але не кидає його, коли зʼєднання закрито.
        query = urlencode({"link": info_hash, "index": file_id})
        url = f"/stream?{query}&preload&stat"
        with contextlib.suppress(TorrentsUnavailable):
            await asyncio.to_thread(self._call, url, timeout=_PRELOAD_WAIT, quiet=True)

    async def peak_speed(self, info_hash: str, within: float) -> float | None:
        body = json.dumps({"action": "get", "hash": info_hash}).encode()
        deadline = time.monotonic() + within
        peak = 0.0
        while True:
            try:
                payload = await asyncio.to_thread(
                    self._call,
                    "/torrents",
                    body,
                    "application/json",
                    timeout=_CALL_TIMEOUT / 2,
                )
            except _NotFound:
                return None
            view = _json(payload)
            speed = view.get("download_speed") if isinstance(view, dict) else None
            if isinstance(speed, int | float):
                peak = max(peak, speed * 8 / 1e6)  # байт/с → Мбіт/с
            if (left := deadline - time.monotonic()) <= 0:
                return peak
            await asyncio.sleep(min(_SPEED_POLL, left))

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
        quiet: bool = False,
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
            error.close()
            if error.code == http.HTTPStatus.NOT_FOUND:
                raise _NotFound("TorrServer не відповідає") from None
            reason = f"HTTP {error.code}"
        except (OSError, http.client.HTTPException) as error:
            reason = type(error).__name__
        if not quiet:
            logger.warning("TorrServer не відповідає: %s", reason)
        raise TorrentsUnavailable("TorrServer не відповідає")


def _json(payload: bytes) -> Any:
    try:
        return json.loads(payload)
    except ValueError:
        raise TorrentsUnavailable("TorrServer відповів не JSON") from None
