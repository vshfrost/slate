"""Канал релізів: GitHub Releases."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import IO

from application.ports.updates import Download

Opener = Callable[[str], IO[bytes]]


class GitHubReleases:
    def __init__(self, repository: str, open_url: Opener, workdir: str) -> None:
        self._repository = repository
        self._open_url = open_url
        self._workdir = workdir

    def latest(self) -> str:
        return ""

    def download(self, version: str) -> AbstractContextManager[Download]:
        raise NotImplementedError
