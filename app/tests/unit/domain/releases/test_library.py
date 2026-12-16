"""Теки й файли `.strm`: назви, шляхи, серії, вміст."""

import pytest

from domain.releases.library import (
    StrmEntry,
    TorrentFile,
    library_name,
    movie_entries,
    release_year,
    safe_segment,
    series_entries,
    stream_line,
)
from domain.releases.stream_title import WorkNames

MB = 1024**2


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Дюна / Dune", "Дюна Dune"),
        ("AC\\DC", "AC DC"),
        ("  Дюна  ", "Дюна"),
        ("Dune: Part Two", "Dune Part Two"),
        ('Що? "Де" <коли>|*', "Що Де коли"),
        ("Mr. Robot...", "Mr. Robot"),
        ("..", "Без назви"),
        (" / ", "Без назви"),
        ("Дві\nстроки\x00", "Дві строки"),
    ],
)
def test_segment_has_no_slash_and_no_edge_spaces(name: str, expected: str) -> None:
    assert safe_segment(name) == expected


def test_long_segment_fits_file_name_limit() -> None:
    segment = safe_segment("Ї" * 500)

    assert segment
    assert len(segment.encode()) <= 200


def test_stream_line_is_one_line_for_the_player() -> None:
    line = stream_line("http://192.168.0.5:8090/", "abc123", 7)

    assert line == "http://192.168.0.5:8090/stream?link=abc123&index=7&play"


@pytest.mark.parametrize(
    ("names", "title", "expected"),
    [
        (WorkNames("Дюна", "Dune"), "whatever", "Dune"),
        (WorkNames("Дюна", ""), "whatever", "Дюна"),
        (WorkNames(), "Дюна / Dune (2021) 2160p WEB-DL", "Дюна"),
        (WorkNames(), "Dune 2021 2160p WEB-DL", "Dune"),
        (WorkNames(), "Severance S02 1080p", "Severance"),
    ],
)
def test_library_name_is_one_title(names: WorkNames, title: str, expected: str) -> None:
    assert library_name(names, title) == expected


@pytest.mark.parametrize(
    ("title", "year"),
    [
        ("Дюна / Dune (2021) 2160p", 2021),
        ("Blade Runner 2049 (2017) BDRip", 2017),
        ("1917 2019 1080p", 2019),
        ("Severance S02 1080p", None),
    ],
)
def test_year_from_release_title(title: str, year: int | None) -> None:
    assert release_year(title) == year


def test_movie_is_the_biggest_video_file() -> None:
    files = [
        TorrentFile(1, 40_000 * MB, "Dune/extras.iso"),
        TorrentFile(2, 20_000 * MB, "Dune/Dune.mkv"),
        TorrentFile(3, 30 * MB, "Dune/sample.mkv"),
    ]

    assert movie_entries("Dune", 2021, files) == (
        StrmEntry(("movies", "Dune (2021)", "Dune (2021).strm"), 2),
    )


def test_movie_without_year_and_without_video() -> None:
    assert movie_entries("Dune", None, [TorrentFile(1, MB, "a.mp4")]) == (
        StrmEntry(("movies", "Dune", "Dune.strm"), 1),
    )
    assert movie_entries("Dune", 2021, [TorrentFile(1, MB, "a.txt")]) == ()


def _episodes(paths: list[str], title: str = "Show S01 1080p") -> list[str]:
    files = [TorrentFile(n, 500 * MB, path) for n, path in enumerate(paths, 1)]
    return [
        f"{entry.path[-2]}/{entry.path[-1]}={entry.file_id}"
        for entry in series_entries("Show", 2024, files, title)
    ]


@pytest.mark.parametrize(
    ("path", "title", "expected"),
    [
        ("Show.S02E05.1080p.mkv", "Show S02", "Season 02/Show S02E05.strm=1"),
        ("show 3x07.mkv", "Show", "Season 03/Show S03E07.strm=1"),
        ("Season 2/05. Name.mkv", "Show", "Season 02/Show S02E05.strm=1"),
        ("Show/05.mkv", "Show S04 1080p", "Season 04/Show S04E05.strm=1"),
        ("Show - 05 (1920x1080).mkv", "Show S01", "Season 01/Show S01E05.strm=1"),
        ("Шоу. Серія 5.mkv", "Show S01", "Season 01/Show S01E05.strm=1"),
        ("Show.E05.720p.mkv", "Show S01", "Season 01/Show S01E05.strm=1"),
        ("Show S01E01-E02.mkv", "Show S01", "Season 01/Show S01E01.strm=1"),
    ],
)
def test_episode_number_from_file_name(path: str, title: str, expected: str) -> None:
    assert _episodes([path], title) == [expected]


def test_series_entries_are_ordered_and_extras_skipped() -> None:
    paths = [
        "Show/Show.S01E02.mkv",
        "Show/Show.S01E01.mkv",
        "Show/Extras/Show.S01E03.mkv",
        "Show/Show.S01E04.sample.mkv",
        "Show/Show.S01E01.srt",
        "Show/Trailer.mkv",
    ]

    assert _episodes(paths) == [
        "Season 01/Show S01E01.strm=2",
        "Season 01/Show S01E02.strm=1",
    ]


def test_series_path_is_under_shows_with_year() -> None:
    entries = series_entries(
        "Show: One/Two", 2024, [TorrentFile(1, MB, "S01E01.mkv")], "Show"
    )

    assert entries[0].path == (
        "shows",
        "Show One Two (2024)",
        "Season 01",
        "Show One Two S01E01.strm",
    )
