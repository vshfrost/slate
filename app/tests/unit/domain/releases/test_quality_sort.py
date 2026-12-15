"""Порядок за якістю (ефективний HDR → роздільність → джерело → UA → сідери → розмір) і ⭐ / 📀."""

from dataclasses import dataclass

import pytest

from domain.releases.chain_profile import ChainConfig, load_chain_config
from domain.releases.quality_sort import (
    RankedRow,
    best_picks,
    quality_key,
    sort_by_quality,
)
from tests.support.releases import (
    DUNE_4K,
    RT,
    RT_REMUX,
    RT_WEB_PLUS,
    TL,
    ranked,
)

DEFAULT = load_chain_config({})
P7_DV = load_chain_config({"TORR_CHAIN_DV_P7": "dv"})
BITRATE = load_chain_config({"TORR_PREFER": "bitrate"})
BITRATE_P7_DV = load_chain_config({"TORR_PREFER": "bitrate", "TORR_CHAIN_DV_P7": "dv"})


def order(cfg: ChainConfig, rows: list[RankedRow]) -> list[int]:
    return [row.seeders for row in sort_by_quality(rows, cfg)]


def dune_4k() -> list[RankedRow]:
    return [ranked(*row) for row in DUNE_4K]


def test_prefer_dv_dune_4k_is_dv_then_remux_hdr10_then_sdr_ukrainian_first() -> None:
    # DV WEB-DL 325🇺🇦, 53🇺🇦, DV TV 63; Remux (P7 → HDR10) 382🇺🇦, 80🇺🇦; SDR 16🇺🇦, 100
    assert order(DEFAULT, dune_4k()) == [325, 53, 63, 382, 80, 16, 100]


def test_p7_shown_as_dv_puts_dv_remux_first_by_source() -> None:
    assert order(P7_DV, dune_4k()) == [382, 80, 325, 53, 63, 16, 100]


def test_bitrate_mode_swaps_effective_hdr_and_source_so_remux_goes_first() -> None:
    assert order(BITRATE, dune_4k()) == [382, 80, 325, 53, 63, 16, 100]


def test_bitrate_mode_with_p7_shown_as_dv_keeps_remux_first() -> None:
    assert order(BITRATE_P7_DV, dune_4k()) == [382, 80, 325, 53, 63, 16, 100]


def test_bitrate_puts_sdr_remux_above_dv_web_dl_but_dv_mode_does_not() -> None:
    rows = [
        ranked(RT_WEB_PLUS, 34.8, 325, RT),
        ranked("Dune: Part Two (2024) UHD BDRemux 2160p SDR 2xUkr/Eng", 60, 90, TL),
    ]
    assert order(DEFAULT, rows) == [325, 90]
    assert order(BITRATE, rows) == [90, 325]


def test_resolution_beats_source_when_hdr_is_equal() -> None:
    rows = [
        ranked("Dune 2024 BDRemux 1080p SDR", 30, 500),
        ranked("Dune 2024 WEB-DL 2160p SDR", 20, 7),
    ]
    assert order(DEFAULT, rows) == [7, 500]


def test_hdr_beats_resolution() -> None:
    rows = [
        ranked("Dune 2024 WEB-DL 2160p SDR", 20, 7),
        ranked("Dune 2024 WEB-DL 1080p HDR10", 10, 5),
    ]
    assert order(DEFAULT, rows) == [5, 7]


def test_source_remux_then_web_dl_then_other() -> None:
    rows = [
        ranked("Dune 2024 BDRip 1080p SDR", 8, 900),
        ranked("Dune 2024 WEB-DL 1080p SDR", 8, 800),
        ranked("Dune 2024 BDRemux 1080p SDR", 8, 700),
    ]
    assert order(DEFAULT, rows) == [700, 800, 900]


def test_ukrainian_audio_beats_seeders_and_seeders_break_the_tie() -> None:
    rows = [
        ranked("Dune 2024 WEB-DL 1080p SDR", 8, 900),
        ranked("Dune 2024 WEB-DL 1080p SDR Dub Ukr", 8, 10),
        ranked("Dune 2024 WEB-DL 1080p SDR Dub", 8, 950),
    ]
    assert order(DEFAULT, rows) == [10, 950, 900]


def test_size_breaks_the_last_tie() -> None:
    rows = [
        ranked("Dune 2024 WEB-DL 1080p SDR", 5, 100),
        ranked("Dune 2024 WEB-DL 1080p SDR", 9, 100),
    ]
    assert [row.size for row in sort_by_quality(rows, DEFAULT)] == [
        9 * 10**9,
        5 * 10**9,
    ]


def test_without_4k_the_best_available_quality_comes_first() -> None:
    rows = [
        ranked("Dune: Part Two (2024) HDTV 480p", 2, 900, RT),
        ranked("Dune: Part Two (2024) WEB-DL 720p 2xUkr/Eng", 3, 500, TL),
        ranked(
            "Dune: Part Two (2024) WEB-DL 1080p 2xUkr/Eng | Sub Ukr/Eng", 8, 300, TL
        ),
        ranked(
            "Dune: Part Two (2024) BDRemux 1080p 2xUkr/Eng | Sub Ukr/Eng", 25, 40, TL
        ),
    ]
    sorted_rows = sort_by_quality(rows, DEFAULT)
    assert [(r.release.res, r.release.source, r.seeders) for r in sorted_rows] == [
        ("1080p", "remux", 40),
        ("1080p", "web-dl", 300),
        ("720p", "web-dl", 500),
        ("other", "hdtv", 900),
    ]


def test_key_shape_is_hdr_resolution_source_ua_seeders_size() -> None:
    row = ranked(RT_REMUX, 69.3, 382)  # Remux, P7 → HDR10 за замовчуванням
    assert quality_key(row, DEFAULT) == (1, 3, 2, True, 382, 69_300_000_000)


def test_bitrate_mode_swaps_the_first_and_third_key_parts() -> None:
    row = ranked(RT_REMUX, 69.3, 382)
    assert quality_key(row, BITRATE) == (2, 3, 1, True, 382, 69_300_000_000)


@dataclass(frozen=True)
class Pick:
    advice: str
    source: str
    name: str


def pick(name: str, advice: str, source: str = "web-dl") -> Pick:
    return Pick(advice, source, name)


def test_star_is_the_first_green_row() -> None:
    star, disc = best_picks([pick("a", "🟢 ок"), pick("b", "🟢 ок")])
    assert (star, disc) == (pick("a", "🟢 ок"), None)


def test_yellow_row_can_be_the_star() -> None:
    star, _ = best_picks([pick("a", "🟡 терпимо")])
    assert star == pick("a", "🟡 терпимо")


@pytest.mark.parametrize("advice", ["🔴 мало сідерів", "🔵 скачати"])
def test_red_and_blue_rows_are_never_the_star(advice: str) -> None:
    star, _ = best_picks([pick("a", advice), pick("b", "🟢 ок")])
    assert star == pick("b", "🟢 ок")


def test_no_green_or_yellow_row_means_no_star_and_no_disc() -> None:
    rows = [pick("a", "🔴 x"), pick("b", "🔵 y", "remux")]
    assert best_picks(rows) == (None, None)


def test_disc_is_the_best_remux_below_a_non_remux_star() -> None:
    rows = [
        pick("web", "🟢 ок"),
        pick("r1", "🟢 ок", "remux"),
        pick("r2", "🟡 ок", "remux"),
    ]
    assert best_picks(rows) == (pick("web", "🟢 ок"), pick("r1", "🟢 ок", "remux"))


def test_disc_is_absent_when_the_star_is_a_remux() -> None:
    rows = [pick("r1", "🟢 ок", "remux"), pick("r2", "🟢 ок", "remux")]
    assert best_picks(rows) == (pick("r1", "🟢 ок", "remux"), None)


def test_disc_is_absent_when_there_is_no_remux() -> None:
    star, disc = best_picks([pick("a", "🟢 ок"), pick("b", "🟢 ок")])
    assert star is not None
    assert disc is None


def test_disc_skips_a_red_remux_and_takes_the_next_green_one() -> None:
    rows = [
        pick("web", "🟢 ок"),
        pick("red", "🔴 x", "remux"),
        pick("green", "🟢 ок", "remux"),
    ]
    assert best_picks(rows) == (pick("web", "🟢 ок"), pick("green", "🟢 ок", "remux"))


def test_disc_is_absent_when_the_only_remux_is_red() -> None:
    rows = [pick("web", "🟢 ок"), pick("red", "🔴 x", "remux")]
    assert best_picks(rows) == (pick("web", "🟢 ок"), None)


def test_empty_list_has_no_picks() -> None:
    assert best_picks([]) == (None, None)
