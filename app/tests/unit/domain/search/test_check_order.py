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
    title: str = "Dune 2021"
    advice: str = ""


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


STREAMS = "🟢 стрім"
NO_DATA = "🔵 скачати (мало даних)"
TOO_SLOW = "🔵 скачати ~5 год"
TOO_FEW = "🔴 не брати (мало сідерів)"


def test_4k_that_should_stream_goes_before_4k_that_should_not() -> None:
    rows = [
        Row(res="2160p", hdr="Dolby Vision", advice=TOO_SLOW),
        Row(res="2160p", hdr="HDR10", advice=STREAMS),
    ]
    assert check_order(rows) == [1, 0]


def test_4k_without_estimate_is_not_dropped_and_goes_after_the_one_that_should_stream() -> (
    None
):
    rows = [
        Row(res="2160p", hdr="Dolby Vision", advice=NO_DATA),
        Row(res="2160p", hdr="SDR", advice=STREAMS),
        Row(res="2160p", hdr="HDR10", advice=TOO_FEW, seeders=4),
    ]
    assert check_order(rows) == [1, 0, 2]


def test_estimate_does_not_reorder_1080p() -> None:
    rows = [
        Row(res="1080p", hdr="Dolby Vision", advice=TOO_SLOW),
        Row(res="1080p", hdr="SDR", advice=STREAMS),
    ]
    assert check_order(rows) == [0, 1]


def test_4k_that_should_not_stream_still_goes_before_1080p_that_should() -> None:
    rows = [
        Row(res="1080p", advice=STREAMS),
        Row(res="2160p", advice=TOO_SLOW),
    ]
    assert check_order(rows) == [1, 0]


UK_EN = ("uk", "en")


def ua(n: int = 1) -> list[Row]:
    return [
        Row(res="2160p", title="Dune 2021 2160p WEB-DL Ukr", seeders=100 - n * i)
        for i in range(n)
    ]


def en(n: int = 1) -> list[Row]:
    return [
        Row(res="2160p", title="Dune 2021 2160p WEB-DL Eng", seeders=90 - n * i)
        for i in range(n)
    ]


def test_languages_of_the_list_alternate_inside_one_resolution() -> None:
    rows = [*ua(2), *en(2)]
    assert check_order(rows, UK_EN) == [0, 2, 1, 3]


def test_alternation_starts_with_the_first_language_of_the_list() -> None:
    rows = [*ua(2), *en(2)]
    assert check_order(rows, ("en", "uk")) == [2, 0, 3, 1]


def test_release_with_two_languages_counts_for_each() -> None:
    rows = [
        Row(res="2160p", title="Dune 2021 2160p Ukr Eng", seeders=100),
        Row(res="2160p", title="Dune 2021 2160p Ukr", seeders=90),
        Row(res="2160p", title="Dune 2021 2160p Eng", seeders=80),
    ]
    assert check_order(rows, UK_EN) == [0, 2, 1]


def test_release_without_named_language_stays_after_named_ones_of_the_same_resolution() -> (
    None
):
    rows = [
        Row(res="2160p", title="Dune 2021 2160p WEB-DL", hdr="Dolby Vision"),
        Row(res="2160p", title="Dune 2021 2160p WEB-DL Ukr", hdr="SDR"),
    ]
    assert check_order(rows, UK_EN) == [1, 0]


def test_release_without_named_language_still_goes_before_lower_resolution() -> None:
    rows = [
        Row(res="1080p", title="Dune 2021 1080p WEB-DL Ukr"),
        Row(res="2160p", title="Dune 2021 2160p WEB-DL"),
    ]
    assert check_order(rows, UK_EN) == [1, 0]


def test_estimate_tiers_stay_before_language_alternation() -> None:
    rows = [
        Row(res="2160p", title="Dune 2021 2160p Ukr", advice=TOO_SLOW),
        Row(res="2160p", title="Dune 2021 2160p Ukr", advice=STREAMS),
        Row(res="2160p", title="Dune 2021 2160p Eng", advice=STREAMS),
    ]
    assert check_order(rows, UK_EN) == [1, 2, 0]


def test_4k_naming_only_other_languages_goes_after_4k_without_a_named_one() -> None:
    rows = [
        Row(res="2160p", title="Dune 2021 2160p WEB-DL Eng", seeders=100),
        Row(res="2160p", title="Dune 2021 2160p WEB-DL", seeders=50),
    ]
    assert check_order(rows, ("uk",)) == [1, 0]


def test_4k_naming_only_other_languages_is_still_read_before_1080p() -> None:
    rows = [
        Row(res="1080p", title="Dune 2021 1080p WEB-DL Ukr"),
        Row(res="2160p", title="Dune 2021 2160p WEB-DL Eng"),
    ]
    assert check_order(rows, ("uk",)) == [1, 0]


def test_4k_naming_a_wanted_language_goes_before_4k_naming_only_others() -> None:
    rows = [
        Row(res="2160p", title="Dune 2021 2160p WEB-DL Eng", seeders=100),
        Row(res="2160p", title="Dune 2021 2160p WEB-DL Ukr", seeders=10),
    ]
    assert check_order(rows, ("uk",)) == [1, 0]


def test_1080p_naming_only_other_languages_is_not_dropped_and_goes_last() -> None:
    rows = [
        Row(res="1080p", title="Dune 2021 1080p WEB-DL Eng", seeders=100),
        Row(res="1080p", title="Dune 2021 1080p WEB-DL Ukr", seeders=10),
    ]
    assert check_order(rows, ("uk",)) == [1, 0]
