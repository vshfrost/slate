"""Яка частина твору в версії: фільм чи серії (сезон, серія). Версії порівнюються за цими ключами."""

from collections.abc import Collection, Sequence

from domain.releases.library import (
    TorrentFile,
    episode_of,
    feature_files,
    strm_episode,
)

Key = tuple[int, int]
MOVIE: Key = (0, 0)  # фільм — один ключ
_LIBRARY_FOLDERS = ("movies", "shows")


def download_keys(
    paths: Sequence[str], *, series: bool, release_title: str
) -> frozenset[Key]:
    """Ключі скачаних відеофайлів; файл серіалу без номера серії ключа не дає."""
    files = [TorrentFile(i, 0, _inside_library(path)) for i, path in enumerate(paths)]
    videos = feature_files(files)
    if not series:
        return frozenset({MOVIE}) if videos else frozenset()
    found = (episode_of(file.path, release_title) for file in videos)
    return frozenset(key for key in found if key is not None)


def strm_keys(paths: Collection[tuple[str, ...]]) -> frozenset[Key]:
    """Ключі `.strm` бібліотеки (шлях від кореня теки `.strm`)."""
    keys: set[Key] = set()
    for path in paths:
        if path and path[0] == "movies":
            keys.add(MOVIE)
        elif (episode := strm_episode(path)) is not None:
            keys.add(episode)
    return frozenset(keys)


def _inside_library(path: str) -> str:
    """Шлях від теки торента: усе до `movies/` чи `shows/` (теки скачувань) відкидається."""
    parts = path.split("/")
    inside = [i for i, part in enumerate(parts) if part in _LIBRARY_FOLDERS]
    return "/".join(parts[inside[-1] + 1 :]) if inside else path
