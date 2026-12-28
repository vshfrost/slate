"""Яку роздачу серіалу можна оновлювати: лише за лінком на `.torrent` топіка."""

from dataclasses import replace

import pytest

from application.ports.searches import SearchRow
from application.ports.torrent_files import STORED_LINK
from application.series.progress import update_link

ROW = SearchRow(
    title="Дюна S01 2024 1080p WEB-DL Ukr",
    link="magnet:?xt=urn:btih:abc",
    indexer="Toloka",
    size=1,
    seeders=1,
    res="1080p",
    source="web-dl",
    hdr="SDR",
    ua=True,
    advice="",
)


def test_torrent_url_of_prowlarr_is_the_update_link() -> None:
    row = replace(ROW, torrent_url="https://prowlarr.test/1/download?link=x")
    assert update_link(row) == ("https://prowlarr.test/1/download?link=x", "")


def test_http_link_without_torrent_url_is_the_update_link() -> None:
    row = replace(ROW, link="https://tracker.test/t/1.torrent")
    assert update_link(row) == ("https://tracker.test/t/1.torrent", "")


def test_magnet_cannot_be_updated() -> None:
    assert update_link(ROW) == ("", "magnet")


def test_own_torrent_file_cannot_be_updated() -> None:
    row = replace(ROW, link=f"{STORED_LINK}0123", indexer="own")
    assert update_link(row) == ("", "own_torrent")


@pytest.mark.parametrize("link", ["", "ftp://host/1.torrent"])
def test_unknown_link_is_treated_as_magnet(link: str) -> None:
    assert update_link(replace(ROW, link=link)) == ("", "magnet")
