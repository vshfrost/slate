"""Залишок місця для нових скачувань: менше з двох — за лімітом і за диском."""

from application.download.space import Space

GB = 1024**3


def test_left_by_limit_is_the_limit_minus_what_slate_downloads_take() -> None:
    space = Space(limit=70 * GB, used=51 * GB, free=500 * GB, pending=0)
    assert space.left == 19 * GB


def test_left_by_disk_is_the_free_space_minus_what_is_still_downloading() -> None:
    space = Space(limit=70 * GB, used=0, free=29 * GB, pending=10 * GB)
    assert space.left == 19 * GB


def test_left_is_the_smaller_of_the_two() -> None:
    by_limit = Space(limit=18 * GB, used=0, free=100 * GB, pending=0)
    by_disk = Space(limit=100 * GB, used=0, free=18 * GB, pending=0)
    assert by_limit.left == 18 * GB
    assert by_disk.left == 18 * GB
    assert Space(limit=18 * GB, used=10 * GB, free=12 * GB, pending=0).left == 8 * GB


def test_left_without_the_disk_figure_is_by_limit_only() -> None:
    space = Space(limit=18 * GB, used=3 * GB, free=None, pending=5 * GB)
    assert space.left == 15 * GB


def test_negative_left_is_zero() -> None:
    assert Space(limit=18 * GB, used=20 * GB, free=None, pending=0).left == 0
    assert Space(limit=70 * GB, used=0, free=5 * GB, pending=9 * GB).left == 0
