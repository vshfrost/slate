"""Кроки для features/setup_services.feature."""

import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from bootstrap.settings import Settings
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.qbittorrent import LocalQBittorrentProfile, QBittorrentWebApi
from infrastructure.setup.torrserver import TorrServerWebApi
from infrastructure.torrents.qbittorrent import QBittorrentDownloads
from infrastructure.torrents.torrserver import TorrServer
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_torrents import FakeQbittorrent, FakeTorrServer

scenarios("features/setup_services.feature")


@pytest.fixture
def qbit(tmp_path: Path) -> FakeQbittorrent:
    return FakeQbittorrent(tmp_path / "qbittorrent" / "qBittorrent.conf")


@pytest.fixture
def torrserver() -> FakeTorrServer:
    return FakeTorrServer()


@given("qBittorrent і TorrServer ще не налаштовані")
def nothing_configured(qbit: FakeQbittorrent, torrserver: FakeTorrServer) -> None:
    assert not qbit.running
    assert torrserver.torrents == []


@when("запускають майстер із кроками qBittorrent і TorrServer")
def run_both(
    session: Session, qbit: FakeQbittorrent, torrserver: FakeTorrServer
) -> None:
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(FakeUfw()),
        qbittorrent=(
            QBittorrentWebApi(
                urlopen=qbit.urlopen, attempts=2, pause=0, sleep=lambda _: None
            ),
            LocalQBittorrentProfile(
                str(qbit.conf_path), systemctl=qbit.systemctl, owner=None
            ),
        ),
        torrserver=TorrServerWebApi(
            urlopen=torrserver.urlopen, attempts=2, pause=0, sleep=lambda _: None
        ),
    )
    wizard = Setup(steps, session.prompter(), session.settings)
    try:
        wizard.run("qbittorrent")
        wizard.run("torrserver")
    except SetupError as error:
        session.error = error


def _route(qbit: FakeQbittorrent, torrserver: FakeTorrServer) -> Callable[..., Any]:
    def urlopen(request: urllib.request.Request, timeout: float | None = None) -> Any:
        if f":{torrserver.port}/" in request.full_url:
            return torrserver.urlopen(request, timeout)
        return qbit.urlopen(request, timeout)

    return urlopen


@then("slate бачить qBittorrent і TorrServer за адресами з налаштувань")
def slate_sees_both(
    session: Session,
    qbit: FakeQbittorrent,
    torrserver: FakeTorrServer,
    portal: BlockingPortal,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert session.error is None, session.error
    qbit.torrents.append("Dune.2021.2160p")
    torrserver.torrents.append("Arrival.2016.1080p")
    for key, value in session.settings.read().items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("SLATE_DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("SLATE_CHAT_CHANNEL", "telegram")
    monkeypatch.setenv("SLATE_TELEGRAM_BOT_TOKEN", "1:token")
    monkeypatch.setenv("SLATE_TELEGRAM_CHAT_ID", "-1")
    monkeypatch.setattr(urllib.request, "urlopen", _route(qbit, torrserver))
    settings = Settings()
    downloads = QBittorrentDownloads(
        base_url=str(settings.qbit_url),
        user=settings.qbit_user,
        password=settings.qbit_password.get_secret_value(),
    )
    streams = TorrServer(
        base_url=str(settings.torrserver_url),
        prowlarr_url="http://127.0.0.1:9696",
        api_key="",
    )
    assert [t.name for t in portal.call(downloads.torrents)] == ["Dune.2021.2160p"]
    assert list(portal.call(streams.listed).values()) == ["Arrival.2016.1080p"]
