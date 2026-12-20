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


def test_season_with_codec_and_episode_range_gives_seven_of_eight() -> None:
    title = "Айда! (2026) WEBRip [H.264/1080p] (сезон 1, серии 1-7 из 8)"
    assert title_episodes(title) == (7, 8)


def test_eight_slash_twelve_is_eight_of_twelve() -> None:
    assert title_episodes("Шоу 8/12") == (8, 12)
