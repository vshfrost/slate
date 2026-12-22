"""Тривалість фільму з Wikidata Query Service (SPARQL, без ключа).

Wikidata вимагає від клієнта User-Agent з назвою застосунку. Збій чи мовчання — тривалість невідома (`None`):
порада тоді за роздільністю, пошук не чекає довше за `timeout`.
"""

import asyncio
import re
from typing import Any
from urllib.parse import urlencode

from infrastructure.media.http import RequestFailed, get_json

USER_AGENT = "slate/1 (https://github.com/vshfrost/slate)"
IMDB_ID = re.compile(r"tt\d+")
# P345 — IMDb-id, P2047 — тривалість (у хвилинах).
QUERY = 'SELECT ?d WHERE {{ ?f wdt:P345 "{imdb}"; wdt:P2047 ?d }} LIMIT 1'


class WikidataRuntimes:
    def __init__(self, *, base_url: str, timeout: float) -> None:
        self._base_url = base_url
        self._timeout = timeout

    async def runtime_min(self, imdb_id: str) -> int | None:
        if not IMDB_ID.fullmatch(imdb_id):
            return None
        query = urlencode({"query": QUERY.format(imdb=imdb_id), "format": "json"})
        try:
            answer = await asyncio.to_thread(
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
            return None
        return _minutes(answer)

    async def original_language(self, imdb_id: str) -> str | None:
        return None


def _minutes(answer: Any) -> int | None:
    try:
        minutes = round(float(answer["results"]["bindings"][0]["d"]["value"]))
    except KeyError, IndexError, TypeError, ValueError:
        return None
    return minutes if minutes > 0 else None
