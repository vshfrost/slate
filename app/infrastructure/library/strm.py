"""Тека `.strm` на диску — окрема бібліотека Jellyfin."""

from collections.abc import Sequence


class FilesystemStrmLibrary:
    def __init__(self, root: str) -> None:
        self._root = root

    async def write(self, files: Sequence[tuple[tuple[str, ...], str]]) -> None:
        return None
