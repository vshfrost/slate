"""Фейковий Jellyfin з RemoteSearch для BDD: замість `urllib.request.urlopen`, мережі нема."""

import io
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from email.message import Message
from typing import Any, Literal

BASE_URL = "http://jellyfin.test:8096"
API_KEY = "jellyfin-test-key"


@dataclass
class Work:
    """Твір, який знає TMDB через Jellyfin: назви за мовою ("uk", "en")."""

    kind: Literal["movie", "tv"]
    tmdb_id: int
    names: dict[str, str]
    year: int | None = None
    premiere: str = ""
    poster: str = ""
    imdb: str = ""  # порожньо — "tt<id TMDB>"
    # Id інших баз у ProviderIds замість Imdb; None — лише Imdb.
    ids: dict[str, str] | None = None
    # Опис за мовою ("uk", "en"); мови нема — поля `Overview` у відповіді нема.
    overviews: dict[str, str] = field(default_factory=dict)


@dataclass
class FakeJellyfinSearch:
    works: list[Work] = field(default_factory=list)
    # Один рядок на запит: «Movie uk Дюна» (за назвою) або «Movie en id 438631» (за id TMDB).
    asked: list[str] = field(default_factory=list)
    down: bool = False

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        prefix = f"{BASE_URL}/Items/RemoteSearch/"
        assert request.full_url.startswith(prefix), "не та адреса RemoteSearch"
        assert request.get_method() == "POST"
        if request.get_header("Authorization") != f'MediaBrowser Token="{API_KEY}"':
            raise self._error(request, 401)
        if self.down:
            raise self._error(request, 503)
        path = request.full_url.removeprefix(prefix)
        assert isinstance(request.data, bytes)
        info = json.loads(request.data)["SearchInfo"]
        language = info["MetadataLanguage"]
        kind: Literal["movie", "tv"] = "movie" if path == "Movie" else "tv"
        tmdb = (info.get("ProviderIds") or {}).get("Tmdb")
        if tmdb is not None:
            self.asked.append(f"{path} {language} id {tmdb}")
            found = [w for w in self.works if w.kind == kind and str(w.tmdb_id) == tmdb]
        else:
            self.asked.append(f"{path} {language} {info['Name']}")
            wanted = info["Name"].casefold()
            found = [
                w
                for w in self.works
                if w.kind == kind and self._matches(w, wanted, language)
            ]
        answer = [self._result(work, language) for work in found]
        return io.BytesIO(json.dumps(answer).encode("utf-8"))

    def _matches(self, work: Work, wanted: str, language: str) -> bool:
        return wanted in work.names[language].casefold()

    @staticmethod
    def _result(work: Work, language: str) -> dict[str, Any]:
        return {
            "Name": work.names.get(language, work.names["en"]),
            "ProductionYear": work.year,
            "PremiereDate": work.premiere or None,
            "ImageUrl": f"https://image.tmdb.org/t/p/original{work.poster}",
            "ProviderIds": {
                "Tmdb": str(work.tmdb_id),
                **(
                    work.ids
                    if work.ids is not None
                    else {"Imdb": work.imdb or f"tt{work.tmdb_id}"}
                ),
            },
            **(
                {"Overview": work.overviews[language]}
                if language in work.overviews
                else {}
            ),
            "SearchProviderName": "TheMovieDb",
        }

    @staticmethod
    def _error(request: urllib.request.Request, status: int) -> urllib.error.HTTPError:
        return urllib.error.HTTPError(
            request.full_url, status, "error", Message(), io.BytesIO(b"{}")
        )
