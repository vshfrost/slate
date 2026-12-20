"""Кількість серій з назви роздачі (title_episodes): кодек і роздільність — не «серії»."""

import pytest

from domain.releases.seasons import title_episodes


@pytest.mark.parametrize(
    "title",
    [
        "Дюна (2021) WEB-DL [H.264/1080p]",
        "Дюна (2021) WEB-DL [H.265/1080p]",
        "Дюна (2021) WEB-DL [H.265/2160p]",
        "Дюна (2021) WEB-DL [AV1/1080p]",
    ],
)
def test_codec_and_resolution_pair_is_not_episodes(title: str) -> None:
    assert title_episodes(title) is None


def test_film_with_codec_resolution_and_hdr_tags_is_not_episodes() -> None:
    title = "Ведьмин лес / Wildwood (2026) WEB-DL [H.265/2160p] [4K, HDR10+, DV 8.1, 10-bit]"
    assert title_episodes(title) is None
