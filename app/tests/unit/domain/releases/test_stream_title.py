"""Назва торента в TorrServer зі збереженого рядка видачі."""

from domain.releases.release_parse import Resolution, Source
from domain.releases.stream_title import StreamRow, WorkNames, build_title

RAW = "Локі / Loki S01 [2021, фантастика, WEB-DL 2160p, Dolby Vision] Дубляж Ukr"


def row(
    title: str = RAW,
    year: str = "2021",
    res: Resolution = "2160p",
    source: Source = "remux",
    *,
    ua_audio: bool = True,
) -> StreamRow:
    return StreamRow(title, year, res, source, ua_audio)


def test_series_with_all_parts() -> None:
    assert (
        build_title(row(), WorkNames("Локі", "Loki"), "Dolby Vision")
        == "Локі / Loki · S01 · 2021 · 4K Dolby Vision · Remux · UA"
    )


def test_movie_has_no_season_and_no_ua_mark_without_ukrainian_audio() -> None:
    r = row(
        title="Дюна: Частина друга / Dune: Part Two [2024, WEB-DL 1080p]",
        year="2024",
        res="1080p",
        source="web-dl",
        ua_audio=False,
    )
    names = WorkNames("Дюна: Частина друга", "Dune: Part Two")
    assert (
        build_title(r, names, "SDR")
        == "Дюна: Частина друга / Dune: Part Two · 2024 · 1080p · WEB-DL"
    )


def test_several_seasons_become_a_range() -> None:
    r = row(
        title="Loki S01-S02 [2021, WEB-DL 1080p]",
        res="1080p",
        source="web-dl",
        ua_audio=False,
    )
    assert (
        build_title(r, WorkNames(en="Loki"), "SDR")
        == "Loki · S01–S02 · 2021 · 1080p · WEB-DL"
    )


def test_season_is_taken_from_a_word_form() -> None:
    r = row(
        title="Локі / Loki Сезон 2 [2023]",
        year="2023",
        res="other",
        source="other",
        ua_audio=False,
    )
    assert (
        build_title(r, WorkNames("Локі", "Loki"), "SDR") == "Локі / Loki · S02 · 2023"
    )


def test_season_is_taken_from_an_episode_count_in_the_title() -> None:
    r = row(title="Loki [1-5 из 10] 2021", res="other", source="other", ua_audio=False)
    assert build_title(r, WorkNames(en="Loki"), "SDR") == "Loki · S01 · 2021"


def test_hdr10_is_shown_after_the_resolution() -> None:
    r = row(title="Dune [2021]", source="bdrip", ua_audio=False)
    assert (
        build_title(r, WorkNames(en="Dune"), "HDR10")
        == "Dune · 2021 · 4K HDR10 · BDRip"
    )


def test_missing_parts_are_skipped() -> None:
    r = StreamRow(title="Dune")
    assert build_title(r, WorkNames(en="Dune"), "SDR") == "Dune"


def test_only_english_name_is_used_alone() -> None:
    assert (
        build_title(row(), WorkNames(en="Loki"), "Dolby Vision")
        == "Loki · S01 · 2021 · 4K Dolby Vision · Remux · UA"
    )


def test_equal_names_are_shown_once() -> None:
    title = build_title(row(), WorkNames("Loki", "loki"), "Dolby Vision")
    assert title.split(" · ")[0] == "Loki"


def test_no_names_falls_back_to_the_raw_title_before_slash() -> None:
    assert build_title(row(), None, "SDR").split(" · ")[0] == "Локі"


def test_no_names_falls_back_to_the_raw_title_before_bracket() -> None:
    r = StreamRow(title="Dune Part Two [2024, WEB-DL]", year="2024")
    assert build_title(r, WorkNames(), "SDR") == "Dune Part Two · 2024"


def test_never_empty() -> None:
    assert build_title(StreamRow(), None, "SDR") == "Без назви"
