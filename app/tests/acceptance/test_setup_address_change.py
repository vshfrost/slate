"""Кроки для features/setup_address_change.feature."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import FirewallRule
from application.setup.address import RefreshAddress
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.jellyfin_refresh import JellyfinLibraryRefresh
from infrastructure.setup.network import IpNetwork
from infrastructure.setup.strm import LocalStrmFiles
from tests.support.setup import FakeIp, FakeServices, FakeUfw, Session
from tests.support.setup_full import FullPass
from tests.support.setup_jellyfin import FakeJellyfinServer

scenarios("features/setup_address_change.feature")


@pytest.fixture
def full(tmp_path: Path) -> FullPass:
    return FullPass(tmp_path)


@pytest.fixture
def strm_root(tmp_path: Path) -> Path:
    return tmp_path / "strm"


@pytest.fixture
def now() -> FakeIp:
    return FakeIp()


@pytest.fixture
def services() -> FakeServices:
    return FakeServices()


@pytest.fixture
def ufw() -> FakeUfw:
    return FakeUfw()


@pytest.fixture
def jellyfin() -> FakeJellyfinServer:
    server = FakeJellyfinServer()
    server.keys["slate"] = "slate-key"
    return server


@given(parsers.parse('адреса сервера "{spec}" видана роутером'))
def dhcp(full: FullPass, spec: str) -> None:
    full.ip.interfaces = [("eth0", spec, True)]


@when("запускають майстер на чистому сервері")
def run_clean(session: Session, full: FullPass) -> None:
    full.run(session)


@given(
    parsers.parse(
        'slate налаштований на адресу "{ip}" з портом TorrServer {port:d}',
    )
)
def configured(session: Session, strm_root: Path, ip: str, port: int) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(
        f"SLATE_LAN_IP={ip}\nSLATE_LAN_CIDR=192.168.1.0/24\n"
        f"SLATE_JELLYFIN_PORT=8096\nSLATE_TORRSERVER_PORT={port}\n"
        f"SLATE_STREAM_BASE_URL=http://{ip}:{port}\nSLATE_STRM_DIR={strm_root}\n"
    )


@given(parsers.parse('у файлі налаштувань "{text}"'))
def env_has(session: Session, text: str) -> None:
    lines = [
        line
        for line in session.env_path.read_text().splitlines()
        if line.partition("=")[0] != text.partition("=")[0]
    ]
    session.env_path.write_text("\n".join([*lines, text]) + "\n")


def _write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@given(parsers.parse('у теці .strm є файл slate "{name}" на "{ip}"'))
def own_strm(strm_root: Path, name: str, ip: str) -> None:
    _write(strm_root, name, f"http://{ip}:8090/stream?link=abc&index=1&play")


@given(parsers.parse('у теці .strm є файл "{name}" з текстом "{text}"'))
def strm_with_text(strm_root: Path, name: str, text: str) -> None:
    _write(strm_root, name, text)


@given(parsers.parse('сервер тепер має адресу "{spec}"'))
@when(parsers.parse('сервер тепер має адресу "{spec}"'))
def now_address(now: FakeIp, spec: str) -> None:
    now.interfaces = [("eth0", spec, False)]
    now.default_routes = [("eth0", 100)]


@given("на сервері зникла мережа")
def network_gone(now: FakeIp) -> None:
    now.interfaces = []
    now.default_routes = []


@when("slate перевіряє адресу сервера")
def check_address(
    session: Session,
    now: FakeIp,
    services: FakeServices,
    ufw: FakeUfw,
    jellyfin: FakeJellyfinServer,
) -> None:
    RefreshAddress(
        IpNetwork(now),
        session.settings,
        LocalStrmFiles(),
        UfwFirewall(ufw),
        services,
        JellyfinLibraryRefresh(urlopen=jellyfin.urlopen),
        session.output.append,
    ).execute()


@then(parsers.parse('файл "{name}" містить "{text}"'))
def strm_has(strm_root: Path, name: str, text: str) -> None:
    assert (strm_root / name).read_text() == text


@then("служби slate перезапущено один раз")
def restarted_once(services: FakeServices) -> None:
    assert services.restarts == 1


@then("служби slate не перезапускали")
def not_restarted(services: FakeServices) -> None:
    assert services.restarts == 0


@then("файл налаштувань порожній")
def env_empty(session: Session) -> None:
    assert not session.env_path.exists() or session.settings.read() == {}


@then(parsers.parse('ufw дозволив порти 8096 і 8090 для "{cidr}"'))
def ufw_allowed(ufw: FakeUfw, cidr: str) -> None:
    assert FirewallRule(cidr, 8096) in ufw.rules
    assert FirewallRule(cidr, 8090) in ufw.rules


@given("у налаштуваннях є адреса й ключ Jellyfin")
def jellyfin_settings(session: Session) -> None:
    env_has(session, "SLATE_JELLYFIN_URL=http://127.0.0.1:8096")
    env_has(session, "SLATE_JELLYFIN_API_KEY=slate-key")


@given("Jellyfin ще запускається")
def jellyfin_starting(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.down = True


@when("Jellyfin вже відповідає")
def jellyfin_up(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.down = False


@when("slate перевіряє адресу сервера знову")
def check_again(
    session: Session,
    now: FakeIp,
    services: FakeServices,
    ufw: FakeUfw,
    jellyfin: FakeJellyfinServer,
) -> None:
    check_address(session, now, services, ufw, jellyfin)


@then(parsers.parse("Jellyfin просили перечитати бібліотеки {times:d} раз"))
@then(parsers.parse("Jellyfin просили перечитати бібліотеки {times:d} рази"))
@then(parsers.parse("Jellyfin просили перечитати бібліотеки {times:d} разів"))
def refreshed(jellyfin: FakeJellyfinServer, times: int) -> None:
    assert jellyfin.refreshes == times
