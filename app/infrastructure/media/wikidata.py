"""Тривалість фільму з Wikidata Query Service (без ключа)."""


class WikidataRuntimes:
    def __init__(self, *, base_url: str, timeout: float) -> None:
        self._base_url = base_url
        self._timeout = timeout

    async def runtime_min(self, imdb_id: str) -> int | None:
        raise NotImplementedError
