"""Канал релізів: GitHub Releases."""

import json
import shutil
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

from application.ports.updates import Download, ReleaseNotFound

# Відкриває адресу; 404 — `FileNotFoundError`.
Opener = Callable[[str], IO[bytes]]

_TIMEOUT = 60
_SUMS = "SHA256SUMS"


def open_url(url: str) -> IO[bytes]:
    if not url.startswith("https://"):
        raise ValueError(url)
    request = urllib.request.Request(  # noqa: S310 — лише https, перевірено вище
        url, headers={"User-Agent": "slate-update", "Accept": "application/json"}
    )
    try:
        return urllib.request.urlopen(request, timeout=_TIMEOUT)  # type: ignore[no-any-return]  # noqa: S310
    except urllib.error.HTTPError as error:
        if error.code == 404:  # noqa: PLR2004
            raise FileNotFoundError(url) from error
        raise


def _tag(version: str) -> str:
    return "v" + version.replace("rc", "-rc")


def _version(tag: str) -> str:
    return tag.removeprefix("v").replace("-rc", "rc")


class GitHubReleases:
    def __init__(self, repository: str, open_url: Opener, workdir: str) -> None:
        self._api = f"https://api.github.com/repos/{repository}/releases"
        self._open_url = open_url
        self._workdir = Path(workdir)

    def _json(self, url: str) -> dict[str, object]:
        with self._open_url(url) as response:
            data: dict[str, object] = json.load(response)
        return data

    def latest(self) -> str:
        return _version(str(self._json(f"{self._api}/latest")["tag_name"]))

    @contextmanager
    def download(self, version: str) -> Iterator[Download]:
        name = f"slate-server-{version}-linux-amd64.tar.gz"
        try:
            release = self._json(f"{self._api}/tags/{_tag(version)}")
            urls = {
                str(asset["name"]): str(asset["browser_download_url"])
                for asset in release["assets"]  # type: ignore[attr-defined]
            }
            with self._open_url(urls[_SUMS]) as response:
                sums = response.read().decode()
            archive = self._workdir / name
            with self._open_url(urls[name]) as source, archive.open("wb") as target:
                shutil.copyfileobj(source, target)
        except (FileNotFoundError, KeyError) as error:
            raise ReleaseNotFound(version) from error
        try:
            yield Download(str(archive), _sum_for(sums, name))
        finally:
            archive.unlink(missing_ok=True)


def _sum_for(sums: str, name: str) -> str:
    for line in sums.splitlines():
        digest, _, file = line.partition("  ")
        if file.strip().removeprefix("*") == name:
            return digest
    raise ReleaseNotFound(name)
