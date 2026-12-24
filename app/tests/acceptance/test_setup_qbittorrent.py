"""Кроки для features/setup_qbittorrent.feature."""

import urllib.request
from pathlib import Path

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import FirewallRule
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from bootstrap.settings import Settings
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.qbittorrent import LocalQBittorrentProfile, QBittorrentWebApi
from infrastructure.torrents.qbittorrent import QBittorrentDownloads
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_torrents import FakeQbittorrent

scenarios("features/setup_qbittorrent.feature")


@pytest.fixture
def qbit(tmp_path: Path) -> FakeQbittorrent:
    return FakeQbittorrent(tmp_path / "qbittorrent" / "qBittorrent.conf")


@pytest.fixture
def ufw() -> FakeUfw:
    return FakeUfw()


def _setup(session: Session, qbit: FakeQbittorrent, ufw: FakeUfw) -> Setup:
    api = QBittorrentWebApi(
        urlopen=qbit.urlopen, attempts=2, pause=0, sleep=lambda _: None
    )
    profile = LocalQBittorrentProfile(
        str(qbit.conf_path), systemctl=qbit.systemctl, owner=None
    )
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(ufw),
        qbittorrent=(api, profile),
    )
    return Setup(steps, session.prompter(), session.settings)


def _run(session: Session, qbit: FakeQbittorrent, ufw: FakeUfw) -> None:
    try:
        _setup(session, qbit, ufw).run("qbittorrent")
    except SetupError as error:
        session.error = error


@given("qBittorrent ще не запускався")
def qbit_never_started(qbit: FakeQbittorrent) -> None:
    assert not qbit.running
    assert not qbit.conf_path.exists()


@given("qBittorrent уже запущений зі старим конфігом")
def qbit_running_with_old_conf(qbit: FakeQbittorrent) -> None:
    qbit.conf_path.parent.mkdir(parents=True)
    qbit.conf_path.write_text("[Preferences]\nWebUI\\Username=admin\n")
    qbit.running = True


@given(parsers.parse("qBittorrent не відповідає на перші {count:d} запитів"))
@given(parsers.parse("qBittorrent не відповідає на перші {count:d} запити"))
def qbit_down(qbit: FakeQbittorrent, count: int) -> None:
    qbit.down_for = count


@given(parsers.parse('на питання "{key}" відповідь повтор один раз'))
def answer_retry_once(session: Session, key: str) -> None:
    session.answers[key] = ["так"]


@given(parsers.parse('крок "qbittorrent" уже пройдено'))
def qbittorrent_done(session: Session, qbit: FakeQbittorrent, ufw: FakeUfw) -> None:
    _run(session, qbit, ufw)
    assert session.error is None, session.error


@given(parsers.parse('у qBittorrent є торент "{name}"'))
def qbit_has_torrent(qbit: FakeQbittorrent, name: str) -> None:
    qbit.torrents.append(name)


@given(parsers.parse('у конфігу qBittorrent додано рядок "{line}"'))
def conf_gets_line(qbit: FakeQbittorrent, line: str) -> None:
    text = qbit.conf_path.read_text()
    qbit.conf_path.write_text(text.rstrip("\n") + "\n" + line + "\n")


@when('запускають крок "qbittorrent"')
def run_qbittorrent(session: Session, qbit: FakeQbittorrent, ufw: FakeUfw) -> None:
    _run(session, qbit, ufw)


@when('запускають крок "qbittorrent" ще раз')
def run_qbittorrent_again(
    session: Session, qbit: FakeQbittorrent, ufw: FakeUfw
) -> None:
    _run(session, qbit, ufw)


@then("qBittorrent стартував один раз")
def started_once(session: Session, qbit: FakeQbittorrent) -> None:
    assert session.error is None, session.error
    assert qbit.events.count("start") == 1


@then(parsers.parse('конфіг на момент першого старту має "{line}"'))
def conf_at_start_has(session: Session, qbit: FakeQbittorrent, line: str) -> None:
    assert session.error is None, session.error
    assert qbit.conf_at_start, "qBittorrent не запускали"
    assert line in (qbit.conf_at_start[0] or "").splitlines()


@then(parsers.parse('конфіг на момент зупинки мав "{line}"'))
def conf_at_stop_has(qbit: FakeQbittorrent, line: str) -> None:
    assert line in (qbit.conf_at_stop[0] or "").splitlines()


@then(parsers.parse('конфіг qBittorrent без відкритого пароля "{password}"'))
def conf_without_password(qbit: FakeQbittorrent, password: str) -> None:
    assert qbit.conf_path.read_text()
    assert password not in qbit.conf_path.read_text()
    assert "WebUI\\Password_PBKDF2=" in qbit.conf_path.read_text()


@then("qBittorrent спершу зупинено, потім запущено")
def stopped_then_started(session: Session, qbit: FakeQbittorrent) -> None:
    assert session.error is None, session.error
    assert qbit.events == ["stop", "start"]


@then("qBittorrent отримав вхід і запит списку торентів")
def login_and_list(session: Session, qbit: FakeQbittorrent) -> None:
    assert session.error is None, session.error
    assert "POST /api/v2/auth/login" in qbit.requests
    assert "GET /api/v2/torrents/info" in qbit.requests


@then("налаштування slate читають qBittorrent за записаними адресою, логіном і паролем")
def slate_sees_qbittorrent(
    session: Session,
    qbit: FakeQbittorrent,
    portal: BlockingPortal,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written = session.settings.read()
    for key, value in written.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("SLATE_DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("SLATE_CHAT_CHANNEL", "telegram")
    monkeypatch.setenv("SLATE_TELEGRAM_BOT_TOKEN", "1:token")
    monkeypatch.setenv("SLATE_TELEGRAM_CHAT_ID", "-1")
    monkeypatch.setattr(urllib.request, "urlopen", qbit.urlopen)
    settings = Settings()
    downloads = QBittorrentDownloads(
        base_url=str(settings.qbit_url),
        user=settings.qbit_user,
        password=settings.qbit_password.get_secret_value(),
    )
    assert portal.call(downloads.torrents) == []
    assert settings.qbit_save_path == "/srv/media/downloads"


@then("майстер зупинився з поясненням, що qBittorrent не відповідає")
def stopped_unavailable(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "qBittorrent" in str(session.error)
    assert "не відповідає" in str(session.error)


@then(parsers.parse('у qBittorrent досі є торент "{name}"'))
def torrent_still_there(session: Session, qbit: FakeQbittorrent, name: str) -> None:
    assert session.error is None, session.error
    assert name in qbit.torrents


@then(parsers.parse('конфіг qBittorrent має рядок "{line}"'))
def conf_has_line(qbit: FakeQbittorrent, line: str) -> None:
    assert line in qbit.conf_path.read_text().splitlines()


@then(parsers.parse('ufw дозволяє порт {port:d} з "{source}"'))
def ufw_allows(ufw: FakeUfw, port: int, source: str) -> None:
    assert FirewallRule(source, port) in ufw.rules, ufw.rules


@then(parsers.parse("ufw не дозволяє порт {port:d}"))
def ufw_denies(ufw: FakeUfw, port: int) -> None:
    assert all(rule.port != port for rule in ufw.rules), ufw.rules


@then(parsers.parse("ufw має рівно 1 правило для порту {port:d}"))
def ufw_has_one(ufw: FakeUfw, port: int) -> None:
    assert len([rule for rule in ufw.rules if rule.port == port]) == 1, ufw.rules


@then(parsers.parse('майстер каже, що порт проксі qBittorrent не відкрито: "{reason}"'))
def proxy_not_opened(session: Session, reason: str) -> None:
    assert any(
        "порт проксі qBittorrent не відкрито" in line and reason in line
        for line in session.output
    ), session.output
