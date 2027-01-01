"""Збірка кількох сезонів: повнота й прогрес — за сезоном, який вибрала людина."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

import pytest

from application.ports.media import TitleMatch
from application.ports.searches import SearchRecord
from application.series.progress import Placed, analyze_season
from domain.releases.library import TorrentFile
from tests.support.search_rows import checked

PACK = checked(title="Rick and Morty S01-S03 1080p WEB-DL")
FILES = [
    TorrentFile(n, 1000, f"Show/Show.S{season:02d}E{e:02d}.mkv")
    for n, (season, e) in enumerate(
        [(1, e) for e in range(1, 11)]
        + [(2, e) for e in range(1, 5)]
        + [(3, e) for e in range(1, 8)],
        start=1,
    )
]
RECORD = SearchRecord(
    id=UUID(int=1),
    query="Rick and Morty",
    created_at=datetime(2027, 1, 1, tzinfo=UTC),
    message_id="",
    rows=(PACK,),
    match=TitleMatch(tmdb_id=44, kind="tv", title="Rick and Morty"),
    chosen=True,
    season=2,
)


class Catalog:
    async def season_episodes(self, tmdb_id: int, season: int) -> int | None:
        return 10


async def analysis(record: SearchRecord) -> Any:
    return await analyze_season(
        cast(Any, Catalog()), record, PACK, Placed(FILES, "Show", 2013)
    )


@pytest.mark.anyio
async def test_pack_with_chosen_season_2_counts_season_2() -> None:
    found = await analysis(RECORD)
    assert (found.season, found.series.have, found.series.total) == (2, 4, 10)


@pytest.mark.anyio
async def test_pack_without_chosen_season_counts_the_newest_season() -> None:
    found = await analysis(replace(RECORD, season=None, chosen=False))
    assert (found.season, found.series.have, found.series.total) == (3, 7, 10)


@pytest.mark.anyio
async def test_chosen_season_missing_in_the_pack_is_ignored() -> None:
    found = await analysis(replace(RECORD, season=9))
    assert found.season == 3
