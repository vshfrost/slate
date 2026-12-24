"""Лист очікування, вибір роздач: поріг першого повідомлення, покращення, пропозиції ⭐/📀/🟢,
порядок перевірок файлів, сезон серіалу, рядок роздачі."""

import json
from dataclasses import replace

from domain.releases.chain_profile import load_chain_config
from domain.releases.release_parse import (
    DvProfile,
    Hdr,
    ParsedRelease,
    Resolution,
    Source,
)
from domain.releases.stream_title import StreamRow, WorkNames, build_title
from domain.waitlist.wait_picks import (
    REMUX,
    STREAM_OK,
    Decision,
    WaitPick,
    decide,
    next_checks,
    pick_line,
    season_picks,
)

CFG = load_chain_config({})
GREEN, YELLOW, RED = "🟢 стрім ок", "🟡 впритул", "🔴 гальмуватиме"
NAMES = WorkNames("Дюна: Частина друга", "Dune: Part Two")


def pick(
    pid: str,
    res: Resolution = "2160p",
    source: Source = "web-dl",
    hdr: Hdr | None = "HDR10",
    advice: str = GREEN,
    seeders: int | None = 50,
    title: str | None = None,
    dv_profile: DvProfile | None = None,
    lang: str = "UA",
) -> WaitPick:
    release = ParsedRelease(res, source, hdr, dv_profile, False, "", True)
    return WaitPick(
        id=pid,
        title=title or f"Dune: Part Two (2024) {source} {res}",
        year="2024",
        release=release,
        advice=advice,
        seeders=seeders,
        lang=lang,
    )


# Видача в порядку quality_key: Remux 4K, WEB-DL 4K, WEB-DL 1080p, WEB-DL 720p.
REMUX_4K = pick("r4k", source="remux", hdr="HDR10")
WEB_4K = pick("w4k", source="web-dl", hdr="HDR10")
WEB_1080 = pick("w1080", res="1080p", hdr="SDR")
WEB_720 = pick("w720", res="720p", hdr="SDR")
CAM_1080 = pick("cam", res="1080p", source="cam", hdr="SDR")


def ids(decision: Decision) -> list[tuple[str, str]]:
    return [(icon, p.id) for icon, p in decision.offers]


def saved(*picks: WaitPick) -> list[int] | None:
    return decide(list(picks), CFG, None).key


# --- перше повідомлення ---


def test_star_2160p_web_notifies() -> None:
    assert decide([WEB_4K, WEB_1080], CFG, None).notify


def test_star_1080p_notifies() -> None:
    assert decide([WEB_1080, WEB_720], CFG, None).notify


def test_star_720p_does_not_notify() -> None:
    got = decide([WEB_720], CFG, None)
    assert not got.notify
    assert got.offers == []


def test_cam_star_does_not_notify_even_at_1080p() -> None:
    assert not decide([CAM_1080], CFG, None).notify


def test_no_star_does_not_notify() -> None:
    assert not decide([pick("bad", advice=RED)], CFG, None).notify
    assert not decide([], CFG, None).notify


def test_yellow_star_notifies() -> None:
    assert decide([pick("y", advice=YELLOW)], CFG, None).notify


def test_720p_star_with_good_cam_above_it_does_not_notify() -> None:
    # CAM відсортований вище лише в цьому синтетичному вході; ⭐ — перший 🟢/🟡 рядок, тобто CAM
    assert not decide([CAM_1080, WEB_720], CFG, None).notify


def test_refusal_carries_a_reason() -> None:
    assert decide([WEB_720], CFG, None).reason != ""


# --- наступні повідомлення ---


def test_saved_key_is_stored_for_the_next_run() -> None:
    assert saved(WEB_1080) is not None


def test_same_quality_does_not_notify_again() -> None:
    assert not decide([WEB_1080], CFG, saved(WEB_1080)).notify


def test_worse_quality_does_not_notify() -> None:
    assert not decide([WEB_1080], CFG, saved(WEB_4K)).notify


def test_better_star_notifies() -> None:
    assert decide([WEB_4K, WEB_1080], CFG, saved(WEB_1080)).notify


def test_saved_key_survives_json_round_trip() -> None:
    key = json.loads(json.dumps(saved(WEB_1080)))
    assert not decide([WEB_1080], CFG, key).notify
    assert decide([WEB_4K], CFG, key).notify


def test_better_disc_alone_notifies() -> None:
    # ⭐ не змінилась, але з'явився 📀 Remux кращої якості, ніж збережене
    assert decide([REMUX_4K, WEB_1080], CFG, saved(WEB_1080)).notify


def test_more_seeders_alone_is_not_an_improvement() -> None:
    more = replace(WEB_1080, seeders=900)
    assert not decide([more], CFG, saved(WEB_1080)).notify


def test_saved_key_after_disc_is_the_better_of_star_and_disc() -> None:
    first = decide([REMUX_4K, WEB_1080], CFG, None)
    assert not decide([REMUX_4K, WEB_1080], CFG, first.key).notify


def test_later_notification_does_not_apply_the_1080p_threshold() -> None:
    assert not decide([WEB_720], CFG, saved(WEB_1080)).notify  # гірше: не слати


def test_unknown_seeders_do_not_break_the_decision() -> None:
    assert decide([replace(WEB_1080, seeders=None)], CFG, None).notify


# --- пропозиції ---


def test_star_only() -> None:
    got = decide([WEB_4K, WEB_1080], CFG, None, checked={"w4k": STREAM_OK})
    assert ids(got) == [("⭐", "w4k")]


def test_disc_is_offered_when_it_is_another_release() -> None:
    star = pick("star", source="web-dl")
    got = decide([star, REMUX_4K], CFG, None, checked={"star": STREAM_OK, "r4k": REMUX})
    assert ("📀", "r4k") in ids(got)


def test_star_that_is_remux_has_no_separate_disc() -> None:
    got = decide([REMUX_4K, WEB_4K], CFG, None, checked={"r4k": STREAM_OK})
    assert ids(got) == [("⭐", "r4k")]


def test_green_added_when_neither_star_nor_disc_is_green_and_ok() -> None:
    star = pick("star", advice=YELLOW)
    disc = pick("disc", source="remux", advice=YELLOW)
    green = pick("g1", res="1080p", hdr="SDR")
    got = decide([star, disc, green], CFG, None, checked={"g1": STREAM_OK})
    assert ids(got) == [("⭐", "star"), ("📀", "disc"), ("🟢", "g1")]


def test_green_not_added_when_star_is_green_and_stream_ok() -> None:
    green = pick("g1", res="1080p", hdr="SDR")
    got = decide(
        [WEB_4K, green], CFG, None, checked={"w4k": STREAM_OK, "g1": STREAM_OK}
    )
    assert ids(got) == [("⭐", "w4k")]


def test_green_added_when_star_is_green_but_not_checked_ok() -> None:
    green = pick("g1", res="1080p", hdr="SDR")
    got = decide([WEB_4K, green], CFG, None, checked={"w4k": REMUX, "g1": STREAM_OK})
    assert ids(got) == [("⭐", "w4k"), ("🟢", "g1")]


def test_green_not_added_when_disc_is_green_and_ok() -> None:
    star = pick("star", advice=YELLOW)
    disc = pick("disc", source="remux")
    green = pick("g1", res="1080p", hdr="SDR")
    got = decide(
        [star, disc, green], CFG, None, checked={"disc": STREAM_OK, "g1": STREAM_OK}
    )
    assert ids(got) == [("⭐", "star"), ("📀", "disc")]


def test_green_must_be_checked_ok_to_be_offered() -> None:
    star = pick("star", advice=YELLOW)
    green = pick("g1", res="1080p", hdr="SDR")
    got = decide([star, green], CFG, None, checked={"g1": REMUX})
    assert ids(got) == [("⭐", "star")]


def test_green_is_the_best_by_quality_among_ok_ones() -> None:
    star = pick("star", advice=YELLOW)
    g_hi = pick("g_hi", res="1080p", hdr="SDR")
    g_lo = pick("g_lo", res="720p", hdr="SDR")
    got = decide(
        [star, g_hi, g_lo], CFG, None, checked={"g_hi": STREAM_OK, "g_lo": STREAM_OK}
    )
    assert ids(got) == [("⭐", "star"), ("🟢", "g_hi")]


def test_the_same_release_is_shown_once() -> None:
    star = pick("star", advice=GREEN)
    got = decide([star], CFG, None, checked={"star": REMUX})
    assert ids(got) == [("⭐", "star")]


def test_no_offers_when_not_notifying() -> None:
    assert decide([WEB_720], CFG, None).offers == []


# --- які файли перевіряти далі ---


def test_order_star_then_disc_then_greens() -> None:
    star = pick("star", advice=YELLOW)
    disc = pick("disc", source="remux", advice=YELLOW)
    g1, g2 = pick("g1", res="1080p"), pick("g2", res="720p")
    assert next_checks([star, disc, g1, g2], {}) == ["star", "disc", "g1"]


def numbered(count: int) -> list[WaitPick]:
    return [pick(f"p{i}", res="1080p", seeders=50 - i) for i in range(count)]


def test_at_most_three() -> None:
    assert len(next_checks(numbered(6), {})) == 3


def test_checked_ones_are_skipped_and_count_toward_the_three() -> None:
    assert next_checks(numbered(6), {"p0": REMUX}) == ["p1", "p2"]
    assert next_checks(numbered(6), {"p0": REMUX, "p1": REMUX, "p2": REMUX}) == []


def test_greens_are_not_checked_when_star_is_green_and_ok() -> None:
    assert next_checks([WEB_4K, WEB_1080, WEB_720], {"w4k": STREAM_OK}) == []


def test_greens_are_checked_when_star_check_failed() -> None:
    got = next_checks([WEB_4K, WEB_1080, WEB_720], {"w4k": REMUX}, min_quality="720p")
    assert got == ["w1080", "w720"]


def test_red_releases_are_not_candidates() -> None:
    assert next_checks([pick("bad", advice=RED)], {}) == []


def test_star_is_checked_first_even_without_green_advice() -> None:
    assert next_checks([pick("star", advice=YELLOW)], {}) == ["star"]


# --- сезон серіалу ---

S1 = pick("s1", res="1080p", title="Дюна / Dune (2021) S01 WEB-DL 1080p")
S2_4K = pick("s2", title="Дюна / Dune (2024) S02 WEB-DL 2160p")
S2_720 = pick("s2lo", res="720p", title="Дюна / Dune (2024) S02 WEB-DL 720p")
PACK = pick("pack", res="1080p", title="Дюна / Dune (2021) S01-S03 WEB-DL 1080p")


def test_only_the_wanted_season_is_kept() -> None:
    got = [p.id for p in season_picks([S1, S2_4K, S2_720], 2)]
    assert got == ["s2", "s2lo"]


def test_season_range_pack_matches_each_season_inside() -> None:
    assert [p.id for p in season_picks([PACK], 2)] == ["pack"]
    assert season_picks([PACK], 4) == []


def test_movie_keeps_everything() -> None:
    assert len(season_picks([S1, S2_4K], None)) == 2


def test_other_season_does_not_make_the_star() -> None:
    assert ids(decide([S2_4K, S1], CFG, None, season=1)) == [("⭐", "s1")]


def test_only_other_seasons_means_no_notification() -> None:
    assert not decide([S2_4K], CFG, None, season=1).notify


def test_next_checks_ignore_other_seasons() -> None:
    assert next_checks([S2_4K, S1], {}, season=1) == ["s1"]


# --- рядок роздачі ---


def test_line_has_icon_torrserver_title_seeds_and_language() -> None:
    assert pick_line(REMUX_4K, "⭐", NAMES, CFG) == (
        "⭐ Дюна: Частина друга / Dune: Part Two · 2024 · 4K HDR10 · Remux · UA"
        " · сіди 50 · UA"
    )


def test_title_matches_stream_title_build_title() -> None:
    row = StreamRow(WEB_1080.title, "2024", "1080p", "web-dl", True)
    line = pick_line(WEB_1080, "📀", NAMES, CFG)
    assert build_title(row, NAMES, "SDR") in line
    assert line.startswith("📀 ")


def test_series_line_has_season() -> None:
    s = pick("s", res="1080p", title="Дюна / Dune (2021) S02 WEB-DL 1080p")
    assert "S02" in pick_line(s, "🟢", NAMES, CFG)


def test_unknown_seeders_show_question_mark() -> None:
    line = pick_line(replace(WEB_1080, seeders=None), "⭐", NAMES, CFG)
    assert "сіди ?" in line


def test_language_comes_from_the_pick() -> None:
    line = pick_line(replace(WEB_1080, lang="RU"), "⭐", NAMES, CFG)
    assert line.endswith("· RU")


def test_dolby_vision_shown_when_the_chain_plays_it() -> None:
    dv = pick("dv", source="remux", hdr="HDR10", dv_profile="P8")
    assert "4K Dolby Vision" in pick_line(dv, "⭐", NAMES, CFG)
