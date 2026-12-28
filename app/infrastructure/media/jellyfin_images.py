"""Jellyfin: постери предметів для крапки «нове» (docs/web-board/README.md#крапка-в-jellyfin, docs/stream.md)."""

import asyncio
import base64
import http.client
import logging
import urllib.error
import urllib.request
from collections.abc import Callable, Collection
from http import HTTPStatus
from typing import Any
from urllib.parse import urlencode

from application.ports.dots import Poster
from application.ports.library import MediaServerUnavailable
from infrastructure.media.http import MAX_BODY, RequestFailed, get_json

logger = logging.getLogger(__name__)

_CHUNK = 50  # скільки id в одному запиті: адреса не має розростатися


class JellyfinImages:
    def __init__(self, *, base_url: str, api_key: str, timeout: float = 10) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    async def tags(self, item_ids: Collection[str]) -> dict[str, str | None]:
        return await self._call(self._tags, sorted(item_ids))

    async def read(self, item_id: str) -> Poster | None:
        return await self._call(self._read, item_id)

    async def write(self, item_id: str, data: bytes, content_type: str) -> str:
        return await self._call(self._write, item_id, data, content_type)

    async def playing(self) -> set[str]:
        return await self._call(self._playing)

    async def _call[**P, R](
        self, call: Callable[P, R], *args: P.args, **kwargs: P.kwargs
    ) -> R:
        if not self._api_key:
            raise MediaServerUnavailable("Ключ Jellyfin не задано")
        try:
            return await asyncio.to_thread(call, *args, **kwargs)
        except RequestFailed:
            raise MediaServerUnavailable("Jellyfin не відповідає") from None

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f'MediaBrowser Token="{self._api_key}"'}

    def _get(self, path: str) -> Any:
        return get_json(
            "Jellyfin",
            f"{self._base_url}{path}",
            headers=self._headers(),
            timeout=self._timeout,
        )

    def _tags(self, item_ids: list[str]) -> dict[str, str | None]:
        found: dict[str, str | None] = {}
        for start in range(0, len(item_ids), _CHUNK):
            query = urlencode({"Ids": ",".join(item_ids[start : start + _CHUNK])})
            for item in self._get(f"/Items?{query}").get("Items") or []:
                found[str(item["Id"])] = (item.get("ImageTags") or {}).get("Primary")
        return found

    def _read(self, item_id: str) -> Poster | None:
        tag = self._tags([item_id]).get(item_id)
        if tag is None:
            return None
        request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
            f"{self._base_url}/Items/{item_id}/Images/Primary",
            headers=self._headers(),
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:  # noqa: S310
                content_type = response.headers.get_content_type()
                return Poster(
                    tag=tag, data=response.read(MAX_BODY), content_type=content_type
                )
        except urllib.error.HTTPError as error:
            status = error.code
            error.close()
            if status == HTTPStatus.NOT_FOUND:
                return None
            reason = f"HTTP {status}"
        except (OSError, http.client.HTTPException) as error:
            reason = type(error).__name__
        raise _unavailable(reason)

    def _write(self, item_id: str, data: bytes, content_type: str) -> str:
        request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
            f"{self._base_url}/Items/{item_id}/Images/Primary",
            data=base64.b64encode(data),
            headers={**self._headers(), "Content-Type": content_type},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout):  # noqa: S310
                pass
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code}"
            error.close()
            raise _unavailable(reason) from None
        except (OSError, http.client.HTTPException) as error:
            raise _unavailable(type(error).__name__) from None
        tag = self._tags([item_id]).get(item_id)
        if tag is None:
            raise _unavailable("постер не записався")
        return tag

    def _playing(self) -> set[str]:
        sessions = self._get("/Sessions")
        if not isinstance(sessions, list):
            raise MediaServerUnavailable("Jellyfin не відповідає")
        ids: set[str] = set()
        for session in sessions:
            item = session.get("NowPlayingItem") if isinstance(session, dict) else None
            if item:
                ids |= {str(item[key]) for key in ("Id", "SeriesId") if item.get(key)}
        return ids


def _unavailable(reason: str) -> MediaServerUnavailable:
    logger.warning("Jellyfin не відповідає: %s", reason)
    return MediaServerUnavailable("Jellyfin не відповідає")
