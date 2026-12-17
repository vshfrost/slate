"""TMDB для перенесення зі старого агента: твори прикладового листа очікування."""

from application.ports.media import TitleMatch, WorkDetails
from tests.support.search import FakeCatalog


class LegacyCatalog(FakeCatalog):
    def __init__(self) -> None:
        super().__init__()
        self.works: dict[int, WorkDetails] = {}
        self.add("Project Hail Mary", "movie", 687163, 2026, "Проєкт «Аве Марія»")
        self.add("Severance", "tv", 95396, 2022, "Розрив")

    def add(self, title: str, kind: str, tmdb_id: int, year: int, ua: str) -> None:
        assert kind in ("movie", "tv")
        match = TitleMatch(
            tmdb_id=tmdb_id,
            kind="movie" if kind == "movie" else "tv",
            title=title,
        )
        # Латинська назва шукається українською — як у застосунку.
        self.matches[(title, "uk-UA")] = match
        self.works[tmdb_id] = WorkDetails(ua=ua, en=title, year=year)

    async def details(self, match: TitleMatch) -> WorkDetails:
        await super().details(match)
        return self.works[match.tmdb_id]
