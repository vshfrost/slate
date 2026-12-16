"""Розбір назви роздачі: роздільність, джерело, HDR, профіль DV, звук, українська доріжка."""

import pytest

from domain.releases.release_parse import ParsedRelease, parse_release
from tests.support.releases import (
    RT,
    RT_DV_TV,
    RT_REMUX,
    RT_SDR,
    RT_WEB_PLUS,
    TL,
    TL_1080,
    TL_REMUX_P7,
    TL_WEB,
)


def p(title: str, tracker: str = RT) -> ParsedRelease:
    return parse_release(title, tracker)


@pytest.mark.parametrize(
    "title",
    [
        "Film 2160p WEB-DL",
        "Film 4K WEB-DL",
        "Film UHD Blu-ray",
        "Film UHD BDRip",
        "Film 4K",
    ],
)
def test_2160p_4k_and_uhd_are_all_2160p(title: str) -> None:
    assert p(title).res == "2160p"


def test_explicit_resolution_beats_uhd_word() -> None:
    assert p("Dune: Prophecy (2024) UHD BDRip [H.265/1080p] [10-bit]").res == "1080p"


def test_uhd_remux_with_2160p_in_brackets_stays_2160p() -> None:
    assert p("Dune: Part Two (2024) UHD BDRemux [H.265/2160p] [4K, HDR]").res == "2160p"


def test_1080p_and_720p() -> None:
    assert p("Film 1080p WEB-DL").res == "1080p"
    assert p("Film 720p HDTV").res == "720p"


def test_other_resolution_is_other() -> None:
    assert p("Film DVDRip 480p").res == "other"
    assert p("Film").res == "other"


@pytest.mark.parametrize(
    "title", ["Film UHD BDRemux 2160p", "Film BDRemux 1080p", "Film Remux 1080p"]
)
def test_uhd_bdremux_bdremux_and_remux_are_remux(title: str) -> None:
    assert p(title).source == "remux"


def test_web_dl_webrip_bdrip_hdtv_are_told_apart() -> None:
    assert p("Film WEB-DL 1080p").source == "web-dl"
    assert p("Film WEBRip 1080p").source == "webrip"
    assert p("Film BDRip 1080p").source == "bdrip"
    assert p("Film HDTV 720p").source == "hdtv"


def test_unknown_source_is_other() -> None:
    assert p("Film 1080p").source == "other"


@pytest.mark.parametrize(
    ("title", "tracker", "res", "source"),
    [
        (RT_REMUX, RT, "2160p", "remux"),
        (RT_WEB_PLUS, RT, "2160p", "web-dl"),
        (RT_DV_TV, RT, "2160p", "web-dl"),
        (RT_SDR, RT, "2160p", "web-dl"),
        (TL_REMUX_P7, TL, "2160p", "remux"),
        (TL_WEB, TL, "2160p", "web-dl"),
        (TL_1080, TL, "1080p", "remux"),
    ],
)
def test_dune_titles_resolution_and_source(
    title: str, tracker: str, res: str, source: str
) -> None:
    parsed = p(title, tracker)
    assert (parsed.res, parsed.source) == (res, source)


def test_hdr10_plus_hdr10_and_sdr_are_told_apart() -> None:
    assert p("Film 2160p WEB-DL HDR10+").hdr == "HDR10+"
    assert p("Film 2160p WEB-DL HDR10").hdr == "HDR10"
    assert p("Film 2160p WEB-DL SDR").hdr == "SDR"


def test_without_hdr_or_dv_is_sdr() -> None:
    assert p("Film 2160p WEB-DL").hdr == "SDR"
    assert p(TL_1080, TL).hdr == "SDR"


@pytest.mark.parametrize(
    "title",
    ["Film 2160p Dolby Vision P5", "Film 2160p Dolby Vision TV", "Film 2160p DV TV"],
)
def test_p5_from_p5_dolby_vision_tv_and_dv_tv(title: str) -> None:
    parsed = p(title)
    assert (parsed.dv_profile, parsed.dv_profile_inferred) == ("P5", False)


@pytest.mark.parametrize(
    "title",
    ["Film 2160p DV P8", "Film 2160p Dolby Vision Profile 8", "Film 2160p DV Hybrid"],
)
def test_p8_from_p8_profile_8_and_hybrid(title: str) -> None:
    parsed = p(title)
    assert (parsed.dv_profile, parsed.dv_profile_inferred) == ("P8", False)


def test_hybrid_without_dv_is_not_dolby_vision() -> None:
    parsed = p("Film 2160p Hybrid HDR10")
    assert (parsed.dv_profile, parsed.hdr) == (None, "HDR10")


def test_p7_explicit_is_not_inferred() -> None:
    parsed = p("Film 2160p Dolby Vision P7")
    assert (parsed.dv_profile, parsed.dv_profile_inferred) == ("P7", False)


def test_dv_without_profile_on_remux_is_p7_inferred() -> None:
    parsed = p("Film UHD BDRemux 2160p Dolby Vision")
    assert (parsed.dv_profile, parsed.dv_profile_inferred) == ("P7", True)


def test_dv_without_profile_on_other_source_is_p8_inferred() -> None:
    parsed = p("Film WEB-DL 2160p Dolby Vision")
    assert (parsed.dv_profile, parsed.dv_profile_inferred) == ("P8", True)


def test_no_dv_means_no_profile_and_not_inferred() -> None:
    parsed = p(TL_1080, TL)
    assert (parsed.dv_profile, parsed.dv_profile_inferred) == (None, False)


def test_dolby_vision_only_has_no_hdr10_layer() -> None:
    assert p("Film 2160p Dolby Vision P5").hdr is None


@pytest.mark.parametrize(
    ("title", "tracker", "hdr", "profile", "inferred"),
    [
        (RT_REMUX, RT, "HDR10", "P7", True),
        (RT_WEB_PLUS, RT, "HDR10+", "P8", True),
        (RT_DV_TV, RT, None, "P5", False),
        (RT_SDR, RT, "SDR", None, False),
        (TL_REMUX_P7, TL, "HDR10", "P7", False),
        (TL_WEB, TL, "HDR10", "P8", True),
        (TL_1080, TL, "SDR", None, False),
    ],
)
def test_dune_titles_hdr_and_dv(
    title: str, tracker: str, hdr: str | None, profile: str | None, inferred: bool
) -> None:
    parsed = p(title, tracker)
    assert (parsed.hdr, parsed.dv_profile, parsed.dv_profile_inferred) == (
        hdr,
        profile,
        inferred,
    )


def test_audio_codecs_are_recognised() -> None:
    assert p("Film 2160p TrueHD 7.1").audio == "TrueHD"
    assert p("Film 2160p Atmos").audio == "Atmos"
    assert p("Film 2160p DTS-HD MA 5.1").audio == "DTS-HD MA"
    assert p("Film 1080p DD+ 5.1").audio == "DD+"


def test_truehd_atmos_are_both_listed() -> None:
    assert p("Film 2160p TrueHD Atmos 7.1").audio == "TrueHD Atmos"


def test_no_audio_marker_gives_empty_audio() -> None:
    assert p("Film 1080p WEB-DL").audio == ""


def test_rutracker_with_dub_ukr_is_ua_audio() -> None:
    assert p(RT_REMUX, RT).ua_audio


def test_rutracker_with_bracketed_ukr_is_ua_audio() -> None:
    assert p(RT_WEB_PLUS, RT).ua_audio


def test_rutracker_without_ukr_is_not_ua_audio() -> None:
    assert not p(RT_DV_TV, RT).ua_audio
    assert not p(RT_SDR, RT).ua_audio


def test_2xukr_on_toloka_is_ua_audio() -> None:
    assert p(TL_WEB, TL).ua_audio


def test_toloka_tracker_alone_is_ua_audio() -> None:
    assert p("Film 1080p WEB-DL", "Toloka").ua_audio


def test_ukrainian_subtitles_only_is_not_ua_audio() -> None:
    assert not p("Film 1080p WEB-DL Eng | Sub Ukr/Eng", RT).ua_audio


def test_ukraine_in_the_name_is_not_ua_audio() -> None:
    assert not p("Ukraine Documentary 1080p WEB-DL", RT).ua_audio


@pytest.mark.parametrize(
    "marker",
    ["CAM", "CAMRip", "TS", "HDTS", "TC", "HDTC", "TELESYNC", "TELECINE", "SCR"],
)
def test_screener_markers_give_source_cam(marker: str) -> None:
    assert p(f"Dune: Part Two (2024) {marker} 1080p").source == "cam"


def test_marker_case_and_separators_do_not_matter() -> None:
    assert p("Dune Part Two 2024 hdts x264").source == "cam"
    assert p("Dune.Part.Two.2024.TELESYNC.720p").source == "cam"


def test_cam_wins_over_web_in_the_same_title() -> None:
    assert p("Dune: Part Two (2024) HDCAM WEB-DL 1080p").source == "cam"


@pytest.mark.parametrize(
    "title",
    [
        TL_WEB,
        TL_1080,
        RT_REMUX,
        "Cast Away (2000) WEB-DL 1080p",
        "Scream (1996) BDRip 1080p",
        "Tracers (2015) WEB-DL 1080p",
    ],
)
def test_normal_releases_are_not_cam(title: str) -> None:
    assert p(title).source != "cam"


def test_whole_dune_remux_row() -> None:
    assert p(RT_REMUX, RT) == ParsedRelease(
        res="2160p",
        source="remux",
        hdr="HDR10",
        dv_profile="P7",
        dv_profile_inferred=True,
        audio="",
        ua_audio=True,
    )
