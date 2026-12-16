"""Вердикт за даними ffprobe: стрім ок, гальмуватиме чи інша роздача."""

from typing import Any

import pytest

from domain.releases.file_check import (
    Verdict,
    analyze,
    interleave_gap,
    sample_starts,
)

MB = 1024**2


def info(*streams: dict[str, Any], duration: str = "100") -> dict[str, Any]:
    return {"streams": list(streams), "format": {"duration": duration}}


def stream(kind: str, codec: str, index: int = 0, **extra: Any) -> dict[str, Any]:
    return {"codec_type": kind, "codec_name": codec, "index": index, **extra}


def test_plain_hevc_streams_fine() -> None:
    result = analyze(info(stream("video", "hevc"), stream("audio", "eac3", 1)))
    assert (result.verdict, result.problems) == (Verdict.STREAM_OK, ())


def test_av1_video_asks_for_another_release() -> None:
    result = analyze(info(stream("video", "av1")))
    assert result.verdict is Verdict.BETTER_RELEASE


@pytest.mark.parametrize("codec", ["dts", "truehd"])
def test_heavy_audio_is_only_a_warning(codec: str) -> None:
    result = analyze(info(stream("video", "hevc"), stream("audio", codec, 1)))
    assert result.verdict is Verdict.STREAM_OK
    assert len(result.problems) == 1


def test_moov_at_end_slows_the_stream_down() -> None:
    result = analyze(info(stream("video", "h264")), moov_at_end=True)
    assert result.verdict is Verdict.SLOW


@pytest.mark.parametrize(
    ("gap", "verdict"), [(100 * MB, Verdict.STREAM_OK), (101 * MB, Verdict.SLOW)]
)
def test_interleave_gap_over_100_mb_slows_the_stream_down(
    gap: int, verdict: Verdict
) -> None:
    result = analyze(info(stream("video", "hevc")), interleave_gap=gap)
    assert result.verdict is verdict


def test_tracks_are_listed_with_language_and_title() -> None:
    result = analyze(
        info(
            stream("video", "hevc"),
            stream("audio", "ac3", 1, tags={"language": "UKR", "title": "Дубляж"}),
            stream("subtitle", "subrip", 2),
        )
    )
    assert [(t.index, t.codec, t.language, t.title) for t in result.audio] == [
        (1, "ac3", "ukr", "Дубляж")
    ]
    assert [t.language for t in result.subtitles] == ["und"]


def test_dolby_vision_profile_comes_from_the_dovi_record() -> None:
    record = {"side_data_type": "DOVI configuration record", "dv_profile": 7}
    result = analyze(info(stream("video", "hevc", side_data_list=[record])))
    assert result.dv_profile == "P7"


def test_interleave_gap_is_the_widest_distance_inside_a_window() -> None:
    data = info(stream("video", "hevc"), stream("audio", "ac3", 1), duration="100")
    starts = sample_starts(data)
    assert starts == [0.0, 25.0, 50.0, 75.0, 95.0]
    packets = [
        {"stream_index": 0, "pts_time": "1", "pos": "1000"},
        {"stream_index": 1, "pts_time": "1", "pos": "3000"},
        {"stream_index": 0, "pts_time": "26", "pos": "5000"},
        {"stream_index": 1, "pts_time": "26", "pos": "95000"},
        {"stream_index": 1, "pts_time": "N/A", "pos": "1"},
    ]
    assert interleave_gap(data, packets, starts) == 90000
