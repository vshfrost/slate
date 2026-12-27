"""qBittorrent WebAPI v2: вхід, список, додавання й видалення торентів."""

import asyncio
import http
import http.client
import json
import logging
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlencode

from application.ports.torrents import (
    DownloadTorrent,
    TorrentSource,
    TorrentsUnavailable,
)
from domain.releases.download_problem import TorrentState

logger = logging.getLogger(__name__)

_TIMEOUT = 5.0  # повільний qBittorrent не гальмує пошук і відповідь на номер
_ETA_UNKNOWN = 8_640_000  # так qBittorrent позначає «нескінченність»
_PIECE_READY = 2
_BOUNDARY = "slate-qbit-upload"
_FORM = "application/x-www-form-urlencoded"


class QBittorrentDownloads:
    def __init__(
        self, *, base_url: str, user: str, password: str, save_path: str = ""
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._save_path = save_path.rstrip("/")
        self._user = user
        self._password = password

    async def progress(self) -> dict[str, float]:
        return {t.info_hash: t.progress for t in await self.torrents()}

    async def torrents(self) -> list[DownloadTorrent]:
        answer = await self._json("/api/v2/torrents/info")
        try:
            return [_torrent(t) for t in answer]
        except (TypeError, KeyError, ValueError, AttributeError) as error:
            raise _unavailable(type(error).__name__) from None

    async def free_space(self) -> int | None:
        answer = await self._json("/api/v2/sync/maindata?rid=0")
        state = answer.get("server_state") if isinstance(answer, dict) else None
        free = state.get("free_space_on_disk") if isinstance(state, dict) else None
        return free if isinstance(free, int) and free >= 0 else None

    async def ready_from_start(self, info_hash: str) -> int | None:
        query = urlencode({"hash": info_hash})
        try:
            states = await self._json(f"/api/v2/torrents/pieceStates?{query}")
        except TorrentsUnavailable:
            return None
        if not isinstance(states, list) or not states:
            return None
        ready = next(
            (i for i, state in enumerate(states) if state != _PIECE_READY), len(states)
        )
        return ready * 100 // len(states)

    async def add(
        self, source: TorrentSource, name: str, category: str, folder: str = ""
    ) -> None:
        cookie = await asyncio.to_thread(self._login)
        # Категорія вже є — 409, це не помилка.
        await asyncio.to_thread(
            self._call,
            "/api/v2/torrents/createCategory",
            cookie,
            urlencode({"category": category}).encode(),
            allow=http.HTTPStatus.CONFLICT,
        )
        fields = {
            "category": category,
            "rename": " ".join(name.split()),  # перенос рядка зламав би multipart
            "sequentialDownload": "true",
            "firstLastPiecePrio": "true",
        }
        if folder and self._save_path:
            fields["savepath"] = f"{self._save_path}/{folder}"
        if source.content is None:
            body = urlencode({"urls": source.link, **fields}).encode()
            content_type = _FORM
        else:
            body = _multipart(fields, source.content)
            content_type = f"multipart/form-data; boundary={_BOUNDARY}"
        answer = await asyncio.to_thread(
            self._call, "/api/v2/torrents/add", cookie, body, content_type
        )
        if not _accepted(answer or b""):
            raise TorrentsUnavailable("qBittorrent відхилив торент")

    async def stop(self, info_hash: str) -> None:
        cookie = await asyncio.to_thread(self._login)
        body = urlencode({"hashes": info_hash}).encode()
        answer = await asyncio.to_thread(
            self._call,
            "/api/v2/torrents/stop",
            cookie,
            body,
            allow=http.HTTPStatus.NOT_FOUND,
        )
        if answer is None:  # qBittorrent 4.x знає лише pause
            await asyncio.to_thread(self._call, "/api/v2/torrents/pause", cookie, body)

    async def remove(self, info_hash: str, *, with_files: bool) -> None:
        cookie = await asyncio.to_thread(self._login)
        body = urlencode(
            {"hashes": info_hash, "deleteFiles": "true" if with_files else "false"}
        ).encode()
        await asyncio.to_thread(self._call, "/api/v2/torrents/delete", cookie, body)

    async def _json(self, path: str) -> Any:
        cookie = await asyncio.to_thread(self._login)
        payload = await asyncio.to_thread(self._call, path, cookie)
        try:
            return json.loads(payload or b"")
        except ValueError as error:
            raise _unavailable(type(error).__name__) from None

    def _login(self) -> str:
        if not self._password:
            raise TorrentsUnavailable("Пароль qBittorrent не задано")
        body = urlencode({"username": self._user, "password": self._password}).encode()
        request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
            f"{self._base_url}/api/v2/auth/login",
            data=body,
            headers={"Referer": self._base_url},
        )
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:  # noqa: S310
                cookie = str(response.headers.get("Set-Cookie", "")).partition(";")[0]
        except urllib.error.HTTPError as error:
            raise _unavailable(f"HTTP {error.code}") from None
        except (OSError, http.client.HTTPException) as error:
            raise _unavailable(type(error).__name__) from None
        if not cookie:
            raise TorrentsUnavailable("qBittorrent відхилив вхід")
        return cookie

    def _call(
        self,
        path: str,
        cookie: str,
        data: bytes | None = None,
        content_type: str = _FORM,
        *,
        allow: int | None = None,
    ) -> bytes | None:
        """POST з тілом `data`, без нього — GET. Код `allow` — не помилка: вертає `None`."""
        headers = {"Cookie": cookie, "Referer": self._base_url}
        if data is not None:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(  # noqa: S310
            self._base_url + path, data=data, headers=headers
        )
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:  # noqa: S310
                return bytes(response.read())
        except urllib.error.HTTPError as error:
            if error.code == allow:
                return None
            raise _unavailable(f"HTTP {error.code}") from None
        except (OSError, http.client.HTTPException) as error:
            raise _unavailable(type(error).__name__) from None


def _unavailable(reason: str) -> TorrentsUnavailable:
    logger.warning("qBittorrent не відповідає: %s", reason)
    return TorrentsUnavailable("qBittorrent не відповідає")


def _torrent(data: dict[str, Any]) -> DownloadTorrent:
    eta = int(data.get("eta", _ETA_UNKNOWN))
    state = str(data.get("state") or "")
    return DownloadTorrent(
        info_hash=str(data["hash"]).lower(),
        name=str(data.get("name") or ""),
        category=str(data.get("category") or ""),
        progress=float(data.get("progress") or 0),
        # Без метаданих qBittorrent віддає -1.
        size=max(0, int(data.get("size") or 0)),
        amount_left=max(0, int(data.get("amount_left") or 0)),
        speed=int(data.get("dlspeed") or 0),
        eta=eta if 0 <= eta < _ETA_UNKNOWN else None,
        content_path=str(data.get("content_path") or ""),
        finished=_finished(state),
        state=_state(state),
        idle_seconds=_idle(data),
    )


_STATES = (  # за початком назви стану qBittorrent
    ("error", TorrentState.ERROR),
    ("missingFiles", TorrentState.MISSING_FILES),
    ("paused", TorrentState.PAUSED),
    ("stopped", TorrentState.PAUSED),
    ("queued", TorrentState.QUEUED),
    ("checking", TorrentState.CHECKING),
    ("moving", TorrentState.OTHER),
    ("allocating", TorrentState.OTHER),
    ("unknown", TorrentState.OTHER),
)


def _state(state: str) -> TorrentState:
    """Стани qBittorrent (4.x і 5.x) до тих, що потрібні slate."""
    return next(
        (found for prefix, found in _STATES if state.startswith(prefix)),
        TorrentState.ACTIVE,
    )


def _idle(data: dict[str, Any]) -> int | None:
    """Скільки секунд нема обміну даними: від останньої активності чи додавання торента."""
    since = max(int(data.get("last_activity") or 0), int(data.get("added_on") or 0))
    return max(0, int(time.time()) - since) if since > 0 else None


def _finished(state: str) -> bool:
    """Не переносить і не перевіряє файли: `…UP` і `uploading` (без стану — теж)."""
    return (
        not state
        or state == "uploading"
        or (state.endswith("UP") and state != "checkingUP")
    )


def _multipart(fields: dict[str, str], content: bytes) -> bytes:
    parts = "".join(
        f'--{_BOUNDARY}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
        for key, value in fields.items()
    )
    head = (
        f"{parts}--{_BOUNDARY}\r\n"
        'Content-Disposition: form-data; name="torrents"; filename="release.torrent"\r\n'
        "Content-Type: application/x-bittorrent\r\n\r\n"
    ).encode()
    return head + content + f"\r\n--{_BOUNDARY}--\r\n".encode()


def _accepted(answer: bytes) -> bool:
    """Старі версії: «Ok.»; нові: порожньо чи JSON з лічильниками; «Fails.» — відмова."""
    text = answer.decode(errors="replace").strip()
    if text in ("", "Ok."):
        return True
    try:
        data = json.loads(text)
    except ValueError:
        return False
    return (
        isinstance(data, dict)
        and data.get("success_count", 0) > 0
        and not data.get("failure_count")
    )
