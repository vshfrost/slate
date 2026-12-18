import pytest

from application.update.versions import version_key


@pytest.mark.parametrize(
    ("older", "newer"),
    [
        ("0.2.0", "0.3.0"),
        ("0.9.0", "0.10.0"),
        ("0.3.0rc1", "0.3.0"),
        ("0.3.0rc1", "0.3.0rc2"),
        ("0.2.9", "0.3.0rc1"),
    ],
)
def test_older_version_sorts_before_newer(older: str, newer: str) -> None:
    assert version_key(older) < version_key(newer)


def test_same_version_has_equal_keys() -> None:
    assert version_key("0.3.0") == version_key("0.3.0")
