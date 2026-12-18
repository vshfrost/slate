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

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        assert request.full_url.startswith(f"{BASE_URL}?"), "не та адреса SPARQL"
        self.timeouts.append(timeout)
        self.user_agents.append(request.get_header("User-agent") or "")
        if self.silent:
            raise TimeoutError("timed out")
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        sparql = query["query"][0]
        found = re.search(r'wdt:P345\s+"(tt\d+)"', sparql)
        assert found, "у запиті нема IMDb-id"
        imdb = found.group(1)
        assert "wdt:P2047" in sparql, "у запиті нема тривалості"
        self.asked.append(imdb)
        rows = (
            [{"d": {"type": "literal", "value": str(self.minutes[imdb])}}]
            if imdb in self.minutes
            else []
        )
        return io.BytesIO(json.dumps({"results": {"bindings": rows}}).encode("utf-8"))
