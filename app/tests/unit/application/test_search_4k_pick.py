"""Вибір ▶️ і ⬇️: спершу роздільність, далі HDR, далі джерело."""

import pytest

from application.search import replies
from tests.support.search_rows import TOO_SLOW, checked, record


def marks(*rows) -> list[tuple[int, str]]:  # type: ignore[no-untyped-def]
    layout = replies.build_layout(record(*rows))
    return [(e.index, e.mark) for e in layout.picks]


def test_4k_hdr10_beats_1080p_dolby_vision_for_stream() -> None:
    dv_1080 = checked(res="1080p", hdr="Dolby Vision")
    hdr10_4k = checked(res="2160p", hdr="HDR10")
    assert marks(dv_1080, hdr10_4k) == [(1, "▶️")]


def test_4k_without_hdr_beats_1080p_dolby_vision_for_stream() -> None:
    dv_1080 = checked(res="1080p", hdr="Dolby Vision")
    sdr_4k = checked(res="2160p", hdr="SDR")
    assert marks(dv_1080, sdr_4k) == [(1, "▶️")]


@pytest.mark.parametrize(
    ("better", "worse"),
    [
        ("Dolby Vision", "HDR10+"),
        ("HDR10+", "HDR10"),
        ("HDR10", "SDR"),
    ],
)
def test_among_4k_the_better_hdr_is_streamed(better: str, worse: str) -> None:
    assert marks(checked(res="2160p", hdr=worse), checked(res="2160p", hdr=better)) == [
        (1, "▶️")
    ]


def test_download_4k_is_offered_next_to_1080p_stream_even_with_worse_hdr() -> None:
    stream = checked(res="1080p", hdr="Dolby Vision")
    download = checked(res="2160p", hdr="SDR", advice=TOO_SLOW)
    assert marks(stream, download) == [(0, "▶️"), (1, "⬇️")]


def test_download_with_lower_resolution_is_hidden_even_with_better_hdr() -> None:
    stream = checked(res="2160p", hdr="SDR")
    download = checked(res="1080p", hdr="Dolby Vision", advice=TOO_SLOW)
    assert marks(stream, download) == [(0, "▶️")]


def test_download_is_the_best_4k_by_hdr_when_nothing_streams() -> None:
    sdr = checked(res="2160p", hdr="SDR", advice=TOO_SLOW)
    dv = checked(res="2160p", hdr="Dolby Vision", advice=TOO_SLOW)
    assert marks(sdr, dv) == [(1, "⬇️")]


def test_download_with_same_screen_and_better_source_is_offered() -> None:
    stream = checked(res="2160p", hdr="HDR10", source="web-dl")
    download = checked(res="2160p", hdr="HDR10", source="remux", advice=TOO_SLOW)
    assert marks(stream, download) == [(0, "▶️"), (1, "⬇️")]
