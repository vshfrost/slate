"""Фейковий Wikidata Query Service для BDD: замість `urllib.request.urlopen`, мережі нема."""

import io
import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

BASE_URL = "http://wikidata.test/sparql"


@dataclass
class FakeWikidata:
    # IMDb-id → тривалість у хвилинах; кого нема, того Wikidata не знає.
    minutes: dict[str, int] = field(default_factory=dict)
    # IMDb-id із кожного запиту й User-Agent та очікування кожного запиту.
    asked: list[str] = field(default_factory=list)
    user_agents: list[str] = field(default_factory=list)
    timeouts: list[float | None] = field(default_factory=list)
    silent: bool = False
    # IMDb-id → коди мов оригіналу (ISO 639-3); кого нема, того Wikidata не знає.
    languages: dict[str, list[str]] = field(default_factory=dict)
    language_asked: list[str] = field(default_factory=list)
    # IMDb-id → жанри англійською; кого нема, того Wikidata не знає.
    genres: dict[str, list[str]] = field(default_factory=dict)
    genre_asked: list[str] = field(default_factory=list)

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        assert request.full_url.startswith(f"{BASE_URL}?"), "не та адреса SPARQL"
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        sparql = query["query"][0]
        about_language = "wdt:P364" in sparql
        about_genres = "wdt:P136" in sparql
        if not about_language and not about_genres:
            # Запити про мову окремо: `user_agents` і `timeouts` — про тривалість.
            self.timeouts.append(timeout)
            self.user_agents.append(request.get_header("User-agent") or "")
        if about_genres:
            self.genre_asked.append(self._imdb(sparql))
        if about_language:
            self.language_asked.append(self._imdb(sparql))
        if self.silent:
            raise TimeoutError("timed out")
        found = re.search(r'wdt:P345\s+"(tt\d+)"', sparql)
        assert found, "у запиті нема IMDb-id"
        imdb = found.group(1)
        if about_genres:
            return io.BytesIO(
                json.dumps(
                    {
                        "results": {
                            "bindings": [
                                {"g": {"type": "literal", "value": name}}
                                for name in self.genres.get(imdb, [])
                            ]
                        }
                    }
                ).encode("utf-8")
            )
        if about_language:
            codes = self.languages.get(imdb, [])
            return io.BytesIO(
                json.dumps(
                    {
                        "results": {
                            "bindings": [
                                {"c": {"type": "literal", "value": code}}
                                for code in codes
                            ]
                        }
                    }
                ).encode("utf-8")
            )
        assert "wdt:P2047" in sparql, "у запиті нема тривалості"
        self.asked.append(imdb)
        rows = (
            [{"d": {"type": "literal", "value": str(self.minutes[imdb])}}]
            if imdb in self.minutes
            else []
        )
        return io.BytesIO(json.dumps({"results": {"bindings": rows}}).encode("utf-8"))

    @staticmethod
    def _imdb(sparql: str) -> str:
        found = re.search(r'wdt:P345\s+"(tt\d+)"', sparql)
        assert found, "у запиті нема IMDb-id"
        return found.group(1)
