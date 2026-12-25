"""Лист очікування: чи краща знайдена якість за надіслану окремо для кожної мови; сезон серіалу."""

import json

from domain.waitlist.wait_picks import improved, in_season, legacy_quality, quality_of

# (1 — звичайна роздача, 0 — екранка; роздільність; HDR; джерело).
FHD_DV = (1, 2, 3, 1)
UHD_HDR10 = (1, 3, 1, 1)
UHD_PLAIN = (1, 3, 0, 1)
FHD_PLAIN = (1, 2, 0, 1)
FHD_SCREENER = (0, 2, 0, 0)


def test_quality_follows_the_search_order_of_a_release() -> None:
    assert quality_of((2, 3, 1), screener=False) == FHD_DV
    assert quality_of((2, 0, 0), screener=True) == FHD_SCREENER


def test_language_without_a_sent_quality_is_new() -> None:
    assert improved({"uk": FHD_PLAIN}, {}) == ["uk"]


def test_same_quality_is_not_an_improvement() -> None:
    assert improved({"uk": FHD_PLAIN}, {"uk": FHD_PLAIN}) == []


def test_worse_quality_is_not_an_improvement() -> None:
    assert improved({"uk": FHD_PLAIN}, {"uk": UHD_PLAIN}) == []


def test_4k_hdr10_beats_1080p_dolby_vision_in_the_same_language() -> None:
    assert improved({"uk": UHD_HDR10}, {"uk": FHD_DV}) == ["uk"]


def test_resolution_counts_before_hdr() -> None:
    assert improved({"uk": FHD_DV}, {"uk": UHD_PLAIN}) == []


def test_other_language_is_new_when_the_first_was_sent() -> None:
    assert improved({"uk": FHD_PLAIN, "ru": FHD_PLAIN}, {"uk": FHD_PLAIN}) == ["ru"]


def test_every_improved_language_is_listed_in_the_order_found() -> None:
    found = {"uk": UHD_HDR10, "ru": FHD_PLAIN}
    assert improved(found, {"uk": FHD_PLAIN}) == ["uk", "ru"]


def test_regular_release_beats_a_screener_of_the_same_screen() -> None:
    assert improved({"uk": FHD_PLAIN}, {"uk": FHD_SCREENER}) == ["uk"]


def test_screener_never_beats_a_regular_release() -> None:
    assert improved({"uk": (0, 3, 3, 2)}, {"uk": FHD_PLAIN}) == []


def test_saved_quality_survives_a_json_round_trip() -> None:
    saved = json.loads(json.dumps({"uk": list(FHD_PLAIN)}))
    assert improved({"uk": FHD_PLAIN}, {k: tuple(v) for k, v in saved.items()}) == []


def test_old_key_is_read_for_the_default_order() -> None:
    # [звичайна, HDR, роздільність, джерело, укр. озвучка] — 1080p WEB-DL без HDR.
    assert legacy_quality([1, 0, 2, 1, 1], "quality") == FHD_PLAIN


def test_old_key_swaps_hdr_and_source_in_the_bitrate_mode() -> None:
    assert legacy_quality([1, 1, 3, 3, 0], "bitrate") == (1, 3, 3, 1)


def test_old_key_without_the_screener_flag_is_a_regular_release() -> None:
    assert legacy_quality([0, 2, 1, 1], "quality") == FHD_PLAIN


def test_old_key_of_a_screener() -> None:
    assert legacy_quality([0, 0, 2, 0, 0], "quality") == FHD_SCREENER


def test_unreadable_old_key_is_none() -> None:
    assert legacy_quality([], "quality") is None


def test_old_key_is_the_baseline_for_a_language_without_a_sent_quality() -> None:
    assert improved({"uk": FHD_PLAIN}, {}, FHD_PLAIN) == []
    assert improved({"uk": UHD_HDR10}, {}, FHD_PLAIN) == ["uk"]


def test_sent_quality_wins_over_the_old_key() -> None:
    assert improved({"uk": FHD_PLAIN}, {"uk": FHD_DV}, UHD_HDR10) == []


def test_only_the_wanted_season_is_kept() -> None:
    assert in_season("Fallout S02 2025 1080p", 2)
    assert not in_season("Fallout S01 2024 2160p", 2)


def test_season_range_pack_matches_each_season_inside() -> None:
    assert in_season("Дюна / Dune (2021) S01-S03 WEB-DL 1080p", 2)
    assert not in_season("Дюна / Dune (2021) S01-S03 WEB-DL 1080p", 4)


def test_movie_keeps_everything() -> None:
    assert in_season("Dune 2021 1080p", None)
    assert in_season("Dune S01 2021 1080p", None)
