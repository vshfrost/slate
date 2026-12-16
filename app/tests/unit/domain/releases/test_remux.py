"""Рішення авторемуксу."""

import pytest

from domain.releases.file_check import FileAnalysis, Track, Verdict, analyze
from domain.releases.remux import (
    MainVideo,
    Plan,
    main_video,
    plan,
    required_bytes,
    result_problem,
)

GB = 1024**3


def _info(*, frame_rate: str = "24000/1001") -> dict[str, object]:
    return {
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "hevc",
                "index": 0,
                "r_frame_rate": frame_rate,
            }
        ],
        "format": {"duration": "9600.5"},
    }


def _analysis(
    *,
    slow: bool = False,
    dv: str | None = None,
    codec: str = "hevc",
    duration: float | None = 100.0,
    audio: tuple[str, ...] = ("ukr",),
) -> FileAnalysis:
    return FileAnalysis(
        verdict=Verdict.STREAM_OK,
        video=(Track(0, codec, "und", ""),),
        audio=tuple(Track(i, "eac3", lang, "") for i, lang in enumerate(audio, 1)),
        dv_profile=dv,
        slow=slow,
        duration=duration,
    )


@pytest.mark.parametrize(
    ("moov_at_end", "gap", "expected"),
    [
        (True, None, True),
        (False, 200 * 1024**2, True),
        (False, 50 * 1024**2, False),
    ],
)
def test_bad_interleave_or_moov_at_end_means_slow(
    moov_at_end: bool, gap: int | None, expected: bool
) -> None:
    analysis = analyze(_info(), moov_at_end=moov_at_end, interleave_gap=gap)

    assert analysis.slow is expected


def test_analysis_keeps_duration_and_frame_rate() -> None:
    analysis = analyze(_info())

    assert (analysis.duration, analysis.frame_rate) == (9600.5, "24000/1001")


def test_samples_next_to_the_film_are_ignored() -> None:
    files = [("/d/sample.mkv", 1 * GB), ("/d/film.mkv", 40 * GB)]

    assert main_video(files) == MainVideo("/d/film.mkv")


def test_several_full_videos_are_left_alone() -> None:
    files = [("/d/S01E01.mkv", 4 * GB), ("/d/S01E02.mkv", 4 * GB)]

    assert main_video(files) == MainVideo(None, several=True)


def test_torrent_without_video_has_nothing_to_remux() -> None:
    assert main_video([]) == MainVideo(None)


@pytest.mark.parametrize(
    ("analysis", "dv_enabled", "path", "expected"),
    [
        (_analysis(slow=True), False, "/d/f.mkv", Plan(remux=True, dv=False)),
        (_analysis(), False, "/d/f.mkv", Plan(remux=False, dv=False)),
        (_analysis(dv="P7"), True, "/d/f.mkv", Plan(remux=False, dv=True)),
        (_analysis(dv="P7"), False, "/d/f.mkv", Plan(remux=False, dv=False)),
        (_analysis(dv="P8"), True, "/d/f.mkv", Plan(remux=False, dv=False)),
        (_analysis(dv="P5"), True, "/d/f.mkv", Plan(remux=False, dv=False)),
        (_analysis(dv="P7", codec="av1"), True, "/d/f.mkv", Plan(False, False)),
    ],
)
def test_plan(
    analysis: FileAnalysis, dv_enabled: bool, path: str, expected: Plan
) -> None:
    assert plan(analysis, dv_enabled=dv_enabled, path=path) == expected


def test_remux_needs_the_file_size_and_five_gigabytes() -> None:
    assert required_bytes(40 * GB, dv=False) == 45 * GB


def test_dolby_vision_needs_two_copies() -> None:
    assert required_bytes(40 * GB, dv=True) == 85 * GB


@pytest.mark.parametrize(
    ("after", "dv", "problem"),
    [
        (_analysis(), False, ""),
        (_analysis(audio=()), False, "доріжки після ремуксу не збігаються"),
        (_analysis(duration=102.0), False, "тривалість після ремуксу не збігається"),
        (_analysis(duration=None), False, "тривалість після ремуксу не збігається"),
        (_analysis(slow=True), False, "ремукс не прибрав проблему"),
        (_analysis(), True, "результат без Dolby Vision профілю 8"),
        (_analysis(dv="P8"), True, ""),
    ],
)
def test_result_is_accepted_only_when_nothing_is_lost(
    after: FileAnalysis, dv: bool, problem: str
) -> None:
    before = _analysis(slow=True, dv="P7" if dv else None)

    assert result_problem(before, after, dv=dv) == problem


def test_plain_remux_must_keep_dolby_vision() -> None:
    problem = result_problem(_analysis(dv="P7"), _analysis(), dv=False)

    assert problem == "після ремуксу пропав Dolby Vision"
