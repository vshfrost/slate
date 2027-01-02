"""Індексатор роздач на Prowlarr: GET /api/v1/search, ключ — у заголовку X-Api-Key."""

import asyncio
import re
from datetime import datetime
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from application.ports.media import (
    CheckTimedOut,
    Indexer,
    IndexUnavailable,
    TrackerState,
)
from domain.releases.ownership import magnet_hash
from domain.search.releases import FoundRelease
from infrastructure.media.http import (
    RequestFailed,
    RequestTimedOut,
    get_json,
    post_for_status,
)

# Фільми, серіали, відео (концерти, стендап). Музику, ігри, книги й XXX не беремо.
CATEGORIES = (2000, 5000, 3020)
# Типові 100 губили роздачі, коли трекерів кілька.
LIMIT = 1000
# Перевірка трекера в Prowlarr триває 0,4–9 с; довше — вважаємо, що трекер не відповів (docs/new-ui/services.md).
CHECK_LIMIT_SECONDS = 30


HTTP_NOT_FOUND = 404
HTTP_BAD_REQUEST = 400


class ProwlarrIndex:
    def __init__(self, *, base_url: str, api_key: str, timeout: float) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    async def search(self, query: str) -> list[FoundRelease]:
        if not self._api_key:
            raise IndexUnavailable("Ключ Prowlarr не задано")
        params = urlencode(
            {
                "query": query,
                "type": "search",
                "limit": LIMIT,
                "categories": CATEGORIES,
            },
            doseq=True,
        )
        try:
            answer = await asyncio.to_thread(
                get_json,
                "Prowlarr",
                f"{self._base_url}/api/v1/search?{params}",
                headers={"X-Api-Key": self._api_key},
                timeout=self._timeout,
            )
        except RequestFailed as error:
            raise IndexUnavailable(str(error)) from None
        if not isinstance(answer, list):
            raise IndexUnavailable("Prowlarr відповів не списком")
        return [found for item in answer if (found := _release(item)) is not None]

    async def names(self) -> list[str]:
        if not self._api_key:
            raise IndexUnavailable("Ключ Prowlarr не задано")
        try:
            answer = await asyncio.to_thread(
                get_json,
                "Prowlarr",
                f"{self._base_url}/api/v1/indexer",
                headers={"X-Api-Key": self._api_key},
                timeout=self._timeout,
            )
        except RequestFailed as error:
            raise IndexUnavailable(str(error)) from None
        if not isinstance(answer, list):
            raise IndexUnavailable("Prowlarr відповів не списком")
        return _tracker_names(answer)

    async def states(self) -> list[TrackerState]:
        """Увімкнені чи ні трекери й до коли Prowlarr тимчасово не питає кожен (`/indexer`, `/indexerstatus`)."""
        if not self._api_key:
            raise IndexUnavailable("Ключ Prowlarr не задано")
        try:
            indexers = await asyncio.to_thread(self._get, "indexer")
            statuses = await asyncio.to_thread(self._get, "indexerstatus")
        except RequestFailed as error:
            raise IndexUnavailable(str(error)) from None
        if not isinstance(indexers, list) or not isinstance(statuses, list):
            raise IndexUnavailable("Prowlarr відповів не списком")
        return _tracker_states(indexers, statuses)

    async def indexers(self) -> list[Indexer]:
        """Усі трекери Prowlarr із приватністю й станом блокування."""
        if not self._api_key:
            raise IndexUnavailable("Ключ Prowlarr не задано")
        try:
            indexers = await asyncio.to_thread(self._get, "indexer")
            statuses = await asyncio.to_thread(self._get, "indexerstatus")
        except RequestFailed as error:
            raise IndexUnavailable(str(error)) from None
        if not isinstance(indexers, list) or not isinstance(statuses, list):
            raise IndexUnavailable("Prowlarr відповів не списком")
        return _indexers(indexers, statuses)

    async def check(self, indexer_id: int) -> Literal["ok", "failed", "gone", "off"]:
        """`GET /indexer/{id}`, потім те саме тіло без змін у `POST /indexer/test`: одна спроба, без повтору.

        Тіло може містити відкриті паролі: воно живе лише в цьому виклику й ніде не пишеться. Текст відмови Prowlarr
        (400) не читається.
        """
        if not self._api_key:
            raise IndexUnavailable("Ключ Prowlarr не задано")
        try:
            body = await asyncio.to_thread(self._get, f"indexer/{indexer_id}")
        except RequestFailed as error:
            if error.status == HTTP_NOT_FOUND:
                return "gone"
            raise IndexUnavailable(str(error)) from None
        if not isinstance(body, dict):
            raise IndexUnavailable("Prowlarr відповів не тим")
        if not body.get("enable"):
            return "off"
        try:
            status = await asyncio.to_thread(
                post_for_status,
                "Prowlarr",
                f"{self._base_url}/api/v1/indexer/test",
                body,
                headers={"X-Api-Key": self._api_key},
                timeout=CHECK_LIMIT_SECONDS,
            )
        except RequestTimedOut:
            raise CheckTimedOut from None
        except RequestFailed as error:
            raise IndexUnavailable(str(error)) from None
        return "ok" if status < HTTP_BAD_REQUEST else "failed"

    def _get(self, path: str) -> Any:
        return get_json(
            "Prowlarr",
            f"{self._base_url}/api/v1/{path}",
            headers={"X-Api-Key": self._api_key},
            timeout=self._timeout,
        )


def _tracker_states(indexers: list[Any], statuses: list[Any]) -> list[TrackerState]:
    """Трекери з `disabledTill` зі стану: без запису про стан трекер не заблокований."""
    till = {
        item["indexerId"]: _moment(item.get("disabledTill"))
        for item in statuses
        if isinstance(item, dict) and isinstance(item.get("indexerId"), int)
    }
    return [
        TrackerState(
            name=item["name"].strip(),
            enabled=bool(item.get("enable")),
            blocked_till=till.get(item.get("id")),
        )
        for item in indexers
        if isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and item["name"].strip()
    ]


def _indexers(indexers: list[Any], statuses: list[Any]) -> list[Indexer]:
    till = {
        item["indexerId"]: _moment(item.get("disabledTill"))
        for item in statuses
        if isinstance(item, dict) and isinstance(item.get("indexerId"), int)
    }
    return [
        Indexer(
            id=item["id"],
            name=item["name"].strip(),
            privacy=str(item.get("privacy") or ""),
            enabled=bool(item.get("enable")),
            blocked_till=till.get(item["id"]),
        )
        for item in indexers
        if isinstance(item, dict)
        and isinstance(item.get("id"), int)
        and isinstance(item.get("name"), str)
        and item["name"].strip()
    ]


def _moment(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _tracker_names(answer: list[Any]) -> list[str]:
    """Назви увімкнених індексаторів Prowlarr."""
    return [
        item["name"].strip()
        for item in answer
        if isinstance(item, dict)
        and item.get("enable")
        and isinstance(item.get("name"), str)
        and item["name"].strip()
    ]


def _release(item: Any) -> FoundRelease | None:
    """Рядок відповіді; без назви чи лінка роздача не потрібна."""
    if not isinstance(item, dict):
        return None
    title = str(item.get("title") or "").strip()
    link = item.get("magnetUrl") or item.get("downloadUrl") or item.get("guid")
    if not title or not isinstance(link, str) or not link:
        return None
    seeders = item.get("seeders")
    categories = item.get("categories") or []
    return FoundRelease(
        title=title,
        indexer=str(item.get("indexer") or "?"),
        link=without_apikey(link),
        torrent_url=_torrent_url(item.get("downloadUrl")),
        page_url=_text(item.get("infoUrl")),
        info_hash=_info_hash(item.get("infoHash"), link),
        size=_number(item.get("size")),
        seeders=-1 if seeders is None else _number(seeders),
        leechers=_number(item.get("leechers")),
        category=next(
            (
                c["id"]
                for c in categories
                if isinstance(c, dict) and isinstance(c.get("id"), int)
            ),
            None,
        ),
    )


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _torrent_url(download: object) -> str:
    if isinstance(download, str) and download.startswith(("http://", "https://")):
        return without_apikey(download)
    return ""


def _info_hash(value: object, link: str) -> str:
    if isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{40}", value):
        return value.lower()
    return magnet_hash(link)


def _number(value: object) -> int:
    return int(value) if isinstance(value, int | float) else 0


def without_apikey(link: str) -> str:
    """Лінк Prowlarr без apikey: ключ не зберігається в базі, його додають при стрімі."""
    parts = urlsplit(link)
    if parts.scheme not in ("http", "https"):
        return link
    query = [
        (name, value)
        for name, value in parse_qsl(parts.query, keep_blank_values=True)
        if name.lower() != "apikey"
    ]
    return urlunsplit(parts._replace(query=urlencode(query)))
