"""Фейковий TVmaze для BDD: замість `urllib.request.urlopen`, мережі нема."""

import io
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from email.message import Message
from typing import Any
from urllib.parse import parse_qs, urlsplit

BASE_URL = "http://tvmaze.test"


@dataclass
class Show:
    """Серіал TVmaze; `seasons` — номер сезону → `episodeOrder` (None — анонсований, серій ще нема)."""

    id: int
    imdb: str | None = None
    tvdb: int | None = None
    average_runtime: int | None = None
    status: str | None = None  # «Running», «Ended»…
    seasons: dict[int, int | None] = field(default_factory=dict)


@dataclass
class FakeTvmaze:
    shows: list[Show] = field(default_factory=list)
    # Один рядок на запит: «lookup imdb tt100088», «lookup thetvdb 121361», «seasons 7».
    asked: list[str] = field(default_factory=list)
    down: bool = False

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        assert request.full_url.startswith(BASE_URL), "не та адреса TVmaze"
        assert request.get_method() == "GET"
        url = urlsplit(request.full_url)
        path = url.path
        if path == "/lookup/shows":
            ((key, [value]),) = parse_qs(url.query).items()
            self.asked.append(f"lookup {key} {value}")
            self._check_up(request)
            show = next(
                (
                    s
                    for s in self.shows
                    if str(s.imdb if key == "imdb" else s.tvdb) == value
                ),
                None,
            )
            if show is None:
                raise self._error(request, 404)
            return self._json(
                {
                    "id": show.id,
                    "runtime": None,
                    "averageRuntime": show.average_runtime,
                    "status": show.status,
                }
            )
        wanted = path.removeprefix("/shows/").removesuffix("/seasons")
        assert path.endswith("/seasons"), "не та адреса TVmaze"
        assert wanted.isdigit(), "не та адреса TVmaze"
        self.asked.append(f"seasons {wanted}")
        self._check_up(request)
        show = next((s for s in self.shows if s.id == int(wanted)), None)
        if show is None:
            raise self._error(request, 404)
        return self._json(
            [
                {"id": 1000 + n, "number": n, "episodeOrder": count}
                for n, count in show.seasons.items()
            ]
        )

    def _check_up(self, request: urllib.request.Request) -> None:
        if self.down:
            raise self._error(request, 503)

    @staticmethod
    def _json(payload: Any) -> io.BytesIO:
        return io.BytesIO(json.dumps(payload).encode("utf-8"))

    @staticmethod
    def _error(request: urllib.request.Request, status: int) -> urllib.error.HTTPError:
        return urllib.error.HTTPError(
            request.full_url, status, "error", Message(), io.BytesIO(b"{}")
        )
