"""Відбір за сідерами й порядок перевірки роздач пошуку."""

from dataclasses import dataclass

from domain.search.check_order import check_order


@dataclass(frozen=True)
class Row:
    res: str = "1080p"
    source: str = "web-dl"
    hdr: str = "SDR"
    ua: bool = False
    seeders: int = 50


def test_two_seeders_are_skipped_when_others_exist() -> None:
    rows = [Row(seeders=2), Row(seeders=5), Row(seeders=0), Row(seeders=1)]
    assert check_order(rows) == [1]


def test_three_seeders_are_checked() -> None:
    assert check_order([Row(seeders=3), Row(seeders=2)]) == [0]


def test_unknown_seeders_are_checked() -> None:
    assert check_order([Row(seeders=-1), Row(seeders=1)]) == [0]


def test_unknown_seeders_count_as_other_candidate() -> None:
    assert check_order([Row(seeders=2), Row(seeders=-1)]) == [1]


def test_nothing_left_after_selection_checks_one_or_two_seeders() -> None:
    rows = [Row(seeders=2), Row(seeders=0), Row(seeders=1)]
    assert check_order(rows) == [0, 2]


def test_only_dead_rows_are_never_checked() -> None:
    assert check_order([Row(seeders=0), Row(seeders=0)]) == []


def test_resolution_goes_4k_then_1080p_then_720p() -> None:
    rows = [Row(res="720p"), Row(res="2160p"), Row(res="1080p")]
    assert check_order(rows) == [1, 2, 0]


def test_lower_resolution_waits_even_when_it_has_better_hdr_and_source() -> None:
    rows = [
        Row(res="1080p", source="remux", hdr="Dolby Vision", seeders=900),
        Row(res="2160p", source="web-dl", hdr="SDR", seeders=10),
    ]
    assert check_order(rows) == [1, 0]


def test_screeners_are_last_even_when_they_are_4k() -> None:
    rows = [Row(res="2160p", source="cam"), Row(res="720p")]
    assert check_order(rows) == [1, 0]


def test_hdr_goes_dolby_vision_then_hdr10plus_then_hdr10_then_sdr() -> None:
    rows = [
        Row(hdr="SDR"),
        Row(hdr="HDR10"),
        Row(hdr="HDR10+"),
        Row(hdr="Dolby Vision"),
    ]
    assert check_order(rows) == [3, 2, 1, 0]


def test_hdr_beats_source_within_resolution() -> None:
    rows = [Row(source="remux", hdr="SDR"), Row(source="web-dl", hdr="HDR10")]
    assert check_order(rows) == [1, 0]


def test_source_goes_remux_then_web_dl_then_other() -> None:
    rows = [Row(source="bluray"), Row(source="web-dl"), Row(source="remux")]
    assert check_order(rows) == [2, 1, 0]


def test_ukrainian_audio_goes_first_at_equal_quality() -> None:
    rows = [Row(ua=False, seeders=900), Row(ua=True, seeders=10)]
    assert check_order(rows) == [1, 0]


def test_more_seeders_go_first_at_equal_quality_and_audio() -> None:
    rows = [Row(seeders=10), Row(seeders=300), Row(seeders=40)]
    assert check_order(rows) == [1, 2, 0]


def test_unknown_seeders_go_after_known_at_equal_quality() -> None:
    assert check_order([Row(seeders=-1), Row(seeders=10)]) == [1, 0]
