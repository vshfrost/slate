"""Каталог назв для перенесення зі старого агента: фейковий Jellyfin з творами прикладового листа очікування.

Застосунок ходить до нього справжнім адаптером `JellyfinCatalog`; мережу підміняє `urllib.request.urlopen`.
"""

import urllib.request
from typing import Any

import pytest

from tests.support.jellyfin_catalog import (
    API_KEY,
    BASE_URL,
    FakeJellyfinSearch,
    Work,
)


class LegacyJellyfin(FakeJellyfinSearch):
    def __init__(self) -> None:
        super().__init__()
        self.add("Project Hail Mary", "movie", 687163, 2026, "Проєкт «Аве Марія»")
        self.add("Severance", "tv", 95396, 2022, "Розрив")

    def add(
        self,
        title: str,
        kind: str,
        tmdb_id: int,
        year: int,
        ua: str,
        poster: str = "",
        ru: str = "",
    ) -> None:
        assert kind in ("movie", "tv")
        names = {"uk": ua, "en": title}
        if ru:
            names["ru"] = ru
        self.works.append(
            Work(
                kind="movie" if kind == "movie" else "tv",
                tmdb_id=tmdb_id,
                names=names,
                year=year,
                poster=poster,
            )
        )

    def _matches(self, work: Work, wanted: str, language: str) -> bool:
        """TMDB шукає за назвою будь-якою мовою, не лише мовою відповіді."""
        return any(wanted in name.casefold() for name in work.names.values())

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Підмінює мережу й задає оточення, з якого імпорт сам збирає каталог."""
        monkeypatch.setattr(urllib.request, "urlopen", self._urlopen)
        monkeypatch.setenv("SLATE_JELLYFIN_URL", BASE_URL)
        monkeypatch.setenv("SLATE_JELLYFIN_API_KEY", API_KEY)

    def _urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> Any:
        return self.urlopen(request, timeout)
