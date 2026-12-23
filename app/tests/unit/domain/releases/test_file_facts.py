"""Дані файлу для журналу: з ffprobe, `None` там, де поля нема."""

from typing import Any

import pytest

from domain.releases.file_check import analyze
from domain.releases.file_facts import (
    AudioFacts,
    FileFacts,
    SubtitleFacts,
    VideoFacts,
    facts_from_json,
    facts_to_json,
)


def info(*streams: dict[str, Any], duration: str = "9600.5") -> dict[str, Any]:
    return {"streams": list(streams), "format": {"duration": duration}}


def stream(kind: str, codec: str, index: int = 0, **extra: Any) -> dict[str, Any]:
    return {"codec_type": kind, "codec_name": codec, "index": index, **extra}


def test_full_file_gives_every_field() -> None:
    result = analyze(
        info(
            stream(
                "video",
                "hevc",
                width=3840,
                height=2160,
                r_frame_rate="24000/1001",
                bit_rate="15000000",
                color_transfer="smpte2084",
            ),
            stream(
                "audio",
                "eac3",
                1,
                channels=6,
                bit_rate="640000",
                tags={"language": "UKR", "title": "Дубляж"},
            ),
            stream("subtitle", "subrip", 2, tags={"language": "eng", "title": "Full"}),
        )
    )
    assert result.facts == FileFacts(
        duration=9600.5,
        video=VideoFacts("hevc", 3840, 2160, "HDR10", 23.976, 15_000_000),
        audio=(AudioFacts("ukr", "eac3", 6, 640_000, "Дубляж"),),
        subtitles=(SubtitleFacts("eng", "subrip", "Full"),),
    )


def test_missing_fields_are_unknown_not_zero() -> None:
    result = analyze(
        info(
            stream("video", "h264"),
            stream("audio", "aac", 1),
            stream("subtitle", "ass", 2),
            duration="oops",
        )
    )
    assert result.facts == FileFacts(
        duration=None,
        video=VideoFacts("h264", None, None, None, None, None),
        audio=(AudioFacts(None, "aac", None, None, None),),
        subtitles=(SubtitleFacts(None, "ass", None),),
    )


def test_dolby_vision_profile_names_the_hdr() -> None:
    side = [{"side_data_type": "DOVI configuration record", "dv_profile": 8}]
    result = analyze(info(stream("video", "hevc", side_data_list=side)))
    assert result.facts is not None
    assert result.facts.video is not None
    assert result.facts.video.hdr == "Dolby Vision P8"


@pytest.mark.parametrize(
    ("transfer", "hdr"),
    [("arib-std-b67", "HLG"), ("bt709", "SDR"), (None, None)],
)
def test_hdr_from_transfer_characteristics(
    transfer: str | None, hdr: str | None
) -> None:
    extra: dict[str, Any] = {} if transfer is None else {"color_transfer": transfer}
    result = analyze(info(stream("video", "hevc", **extra)))
    assert result.facts is not None
    assert result.facts.video is not None
    assert result.facts.video.hdr == hdr


def test_bitrate_falls_back_to_the_container_tag() -> None:
    result = analyze(
        info(stream("audio", "ac3", 1, tags={"BPS": "384000"}), stream("video", "hevc"))
    )
    assert result.facts is not None
    assert result.facts.audio[0].bitrate == 384_000


def test_zero_over_zero_frame_rate_is_unknown() -> None:
    result = analyze(info(stream("video", "hevc", r_frame_rate="0/0")))
    assert result.facts is not None
    assert result.facts.video is not None
    assert result.facts.video.frame_rate is None


def test_file_without_video_has_no_video_facts() -> None:
    result = analyze(info(stream("audio", "aac", 1)))
    assert result.facts is not None
    assert result.facts.video is None


@pytest.mark.parametrize(
    ("codec", "profile", "spatial"),
    [
        ("truehd", "Dolby TrueHD + Dolby Atmos", "Dolby Atmos"),
        ("eac3", "Dolby Digital Plus + Dolby Atmos", "Dolby Atmos"),
        ("dts", "DTS-HD MA + DTS:X", "DTS:X"),
        ("dts", "DTS-HD MA + DTS:X IMAX", "DTS:X"),
    ],
)
def test_surround_object_audio_is_named(codec: str, profile: str, spatial: str) -> None:
    result = analyze(info(stream("audio", codec, 1, profile=profile)))
    assert result.facts is not None
    assert result.facts.audio[0].spatial == spatial


def test_ordinary_audio_next_to_atmos_has_no_label() -> None:
    result = analyze(
        info(
            stream("audio", "truehd", 1, profile="Dolby TrueHD + Dolby Atmos"),
            stream("audio", "eac3", 2, profile="Dolby Digital Plus"),
            stream("audio", "dts", 3, profile="DTS-HD MA"),
            stream("audio", "aac", 4, profile="LC"),
            stream("audio", "eac3", 5),
        )
    )
    assert result.facts is not None
    assert [track.spatial for track in result.facts.audio] == [
        "Dolby Atmos",
        None,
        None,
        None,
        None,
    ]


def _atmos_facts() -> FileFacts:
    result = analyze(
        info(stream("audio", "truehd", 1, profile="Dolby TrueHD + Dolby Atmos"))
    )
    assert result.facts is not None
    assert result.facts.audio[0].spatial == "Dolby Atmos"
    return result.facts


def test_spatial_label_survives_the_json_round_trip() -> None:
    facts = _atmos_facts()
    assert facts_from_json(facts_to_json(facts)) == facts


def test_old_record_without_spatial_opens_as_unknown() -> None:
    old = facts_to_json(_atmos_facts())
    del old["audio"][0]["spatial"]
    assert facts_from_json(old).audio[0].spatial is None
