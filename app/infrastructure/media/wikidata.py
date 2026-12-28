"""Тривалість, мова оригіналу й жанри фільму з Wikidata Query Service (SPARQL, без ключа).

Wikidata вимагає від клієнта User-Agent з назвою застосунку. Збій чи мовчання — тривалість, мова чи жанри невідомі (`None`):
порада тоді за роздільністю, групи видачі за мовою, пошук не чекає довше за `timeout`.
"""

import asyncio
import re
from typing import Any
from urllib.parse import urlencode

from application.ports.media import CatalogUnavailable
from infrastructure.media.http import RequestFailed, get_json

USER_AGENT = "slate/1 (https://github.com/vshfrost/slate)"
IMDB_ID = re.compile(r"tt\d+")
# P345 — IMDb-id, P2047 — тривалість (у хвилинах).
QUERY = 'SELECT ?d WHERE {{ ?f wdt:P345 "{imdb}"; wdt:P2047 ?d }} LIMIT 1'
# P364 — мова оригіналу (елемент), P220 — її код ISO 639-3. Двох рядків досить, щоб побачити «кілька мов».
LANGUAGE_QUERY = 'SELECT DISTINCT ?c WHERE {{ ?f wdt:P345 "{imdb}"; wdt:P364 ?l . ?l wdt:P220 ?c }} LIMIT 2'
# P136 — жанр (елемент), підпис англійською.
GENRES_QUERY = (
    'SELECT DISTINCT ?g WHERE {{ ?f wdt:P345 "{imdb}"; wdt:P136 ?e . '
    '?e rdfs:label ?g FILTER(lang(?g) = "en") }} LIMIT 20'
)


class WikidataRuntimes:
    def __init__(self, *, base_url: str, timeout: float) -> None:
        self._base_url = base_url
        self._timeout = timeout

    async def runtime_min(self, imdb_id: str) -> int | None:
        answer = await self._ask(QUERY, imdb_id)
        return None if answer is None else _minutes(answer)

    async def original_language(self, imdb_id: str) -> str | None:
        answer = await self._ask(LANGUAGE_QUERY, imdb_id)
        return None if answer is None else _language(answer)

    async def genres(self, imdb_id: str) -> list[str] | None:
        answer = await self._ask(GENRES_QUERY, imdb_id)
        return None if answer is None else _genres(answer)

    async def card_facts(self, imdb_id: str) -> tuple[list[str] | None, int | None]:
        """Жанри й тривалість для картки.

        Raises: CatalogUnavailable: Wikidata мовчить чи збоїть, тож «не знаю» від збою не відрізнити.
        """
        try:
            genres = await self._ask(GENRES_QUERY, imdb_id, strict=True)
            minutes = await self._ask(QUERY, imdb_id, strict=True)
        except RequestFailed:
            raise CatalogUnavailable("Wikidata не відповідає") from None
        return (
            None if genres is None else _genres(genres),
            None if minutes is None else _minutes(minutes),
        )

    async def _ask(self, template: str, imdb_id: str, *, strict: bool = False) -> Any:
        """Відповідь SPARQL; `None` — IMDb-id негодящий, Wikidata мовчить чи збоїть.

        `strict`: збій Wikidata кидає `RequestFailed`, а не `None`.
        """
        if not IMDB_ID.fullmatch(imdb_id):
            return None
        query = urlencode({"query": template.format(imdb=imdb_id), "format": "json"})
        try:
            return await asyncio.to_thread(
                get_json,
                "Wikidata",
                f"{self._base_url}?{query}",
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/sparql-results+json",
                },
                timeout=self._timeout,
            )
        except RequestFailed:
            if strict:
                raise
            return None


def _minutes(answer: Any) -> int | None:
    try:
        minutes = round(float(answer["results"]["bindings"][0]["d"]["value"]))
    except KeyError, IndexError, TypeError, ValueError:
        return None
    return minutes if minutes > 0 else None


def _genres(answer: Any) -> list[str] | None:
    """Підписи жанрів англійською, без повторів; жанрів нема — невідомо."""
    try:
        names = [
            str(row["g"]["value"]).strip() for row in answer["results"]["bindings"]
        ]
    except KeyError, TypeError:
        return None
    found = list(dict.fromkeys(name for name in names if name))
    return found or None


def _language(answer: Any) -> str | None:
    """Код мови, коли Wikidata називає рівно одну; нема мов чи їх кілька — невідомо."""
    try:
        codes = {row["c"]["value"] for row in answer["results"]["bindings"]}
    except KeyError, TypeError:
        return None
    return codes.pop() if len(codes) == 1 else None
