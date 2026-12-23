"""TVmaze: чи серіал ще виходить — за полем `status` відповіді."""

import asyncio
import urllib.request

import pytest

from infrastructure.media.tvmaze import TvmazeShows
from tests.support.tvmaze import BASE_URL, FakeTvmaze, Show


def _find(monkeypatch: pytest.MonkeyPatch, status: str | None) -> bool | None:
    tvmaze = FakeTvmaze(shows=[Show(id=7, imdb="tt100088", status=status)])
    monkeypatch.setattr(urllib.request, "urlopen", tvmaze.urlopen)
    shows = TvmazeShows(base_url=BASE_URL, timeout=1)
    found = asyncio.run(shows.find(imdb="tt100088", tvdb=None))
    assert found is not None
    return found.running


def test_status_running_means_still_airing(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _find(monkeypatch, "Running") is True


def test_status_ended_means_not_airing(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _find(monkeypatch, "Ended") is False


def test_status_to_be_determined_means_not_airing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _find(monkeypatch, "To Be Determined") is False
