"""Яка частина твору в версії: фільм чи серії (сезон, серія). Версії порівнюються за цими ключами."""

from collections.abc import Collection, Sequence

Key = tuple[int, int]
MOVIE: Key = (0, 0)  # фільм — один ключ


def download_keys(
    paths: Sequence[str], *, series: bool, release_title: str
) -> frozenset[Key]:
    """Ключі скачаних відеофайлів; файл серіалу без номера серії ключа не дає."""
    raise NotImplementedError


def strm_keys(paths: Collection[tuple[str, ...]]) -> frozenset[Key]:
    """Ключі `.strm` бібліотеки (шлях від кореня теки `.strm`)."""
    raise NotImplementedError
