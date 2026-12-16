"""Hash роздачі й позначка «вже є»."""

import pytest

from domain.releases.ownership import magnet_hash, owned_label

HEX = "0123456789abcdef0123456789abcdef01234567"


@pytest.mark.parametrize(
    ("link", "expected"),
    [
        (f"magnet:?xt=urn:btih:{HEX.upper()}&dn=x", HEX),
        ("magnet:?xt=urn:btih:AERUKZ4JVPG66AJDIVTYTK6N54ASGRLH", HEX),
        ("magnet:?xt=urn:btih:short", ""),
        (f"http://tracker.example/{HEX}.torrent", ""),
    ],
)
def test_magnet_hash(link: str, expected: str) -> None:
    assert magnet_hash(link) == expected


@pytest.mark.parametrize(
    ("streaming", "downloads", "expected"),
    [
        (set(), {}, ""),
        ({HEX}, {}, "✅ вже на стрімі"),
        (set(), {HEX: 1.0}, "✅ скачано"),
        ({HEX}, {HEX: 0.29}, "✅ качається 29%"),
        (set(), {HEX: 0.999}, "✅ качається 99%"),
    ],
)
def test_owned_label(
    streaming: set[str], downloads: dict[str, float], expected: str
) -> None:
    assert owned_label(HEX, streaming, downloads) == expected


def test_unknown_hash_is_never_owned() -> None:
    assert owned_label("", {""}, {"": 1.0}) == ""
