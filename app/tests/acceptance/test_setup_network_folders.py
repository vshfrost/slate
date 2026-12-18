"""Кроки для features/setup_network_folders.feature."""

import grp
import json
import os
import pwd
import stat
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import LanAddress
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.network import parse_ip_addr
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_steps import (
    answer,
    env_has,
    output_has,
    output_lacks,
    session,
    stopped_on_question,
)

__all__ = [
    "answer",
    "env_has",
    "output_has",
    "output_lacks",
    "session",
    "stopped_on_question",
]

scenarios("features/setup_network_folders.feature")

USER = pwd.getpwuid(os.getuid()).pw_name
GROUP = grp.getgrgid(os.getgid()).gr_name


@pytest.fixture
def addresses() -> list[LanAddress]:
    return []


def _run(session: Session, addresses: list[LanAddress], name: str) -> None:
    steps = build_steps(
        FakeNetwork(addresses), LocalFolders(), FakeUfw(), service_user=USER
    )
    try:
        Setup(steps, session.prompter(), session.settings).run(name)
    except SetupError as error:
        session.error = error


def _address(spec: str, *, dynamic: bool) -> LanAddress:
    address, _, prefix = spec.partition("/")
    return LanAddress(address, int(prefix), dynamic)


@given(parsers.parse('сервер має адресу "{spec}" закріплену'))
def static_address(addresses: list[LanAddress], spec: str) -> None:
    addresses.append(_address(spec, dynamic=False))


@given(parsers.parse('сервер має адресу "{spec}" від DHCP'))
def dhcp_address(addresses: list[LanAddress], spec: str) -> None:
    addresses.append(_address(spec, dynamic=True))


@given("сервер без адрес")
def no_addresses() -> None:
    return None


@when(parsers.parse('запускають крок "{name}"'))
def run_step(session: Session, addresses: list[LanAddress], name: str) -> None:
    _run(session, addresses, name)


@when(parsers.parse('запускають крок "{name}" з типовими відповідями'))
def run_step_defaults(
    session: Session, addresses: list[LanAddress], name: str
) -> None:
    _run(session, addresses, name)


@then(parsers.parse('у файлі налаштувань "{key}" дорівнює "{value}"'))
def env_equals(session: Session, key: str, value: str) -> None:
    assert session.error is None
    assert session.settings.read()[key] == value


@then("майстер зупинився з повідомленням про відсутню адресу")
def no_address_error(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "LAN-адрес" in str(session.error)


# Розбір ip -j addr
def _ip_json(*entries: tuple[str, str, int]) -> str:
    return json.dumps(
        [
            {
                "ifname": "eth0",
                "addr_info": [
                    {
                        "family": "inet",
                        "local": local,
                        "prefixlen": 24,
                        "scope": scope,
                        "valid_life_time": lifetime,
                    }
                    for local, scope, lifetime in entries
                ],
            }
        ]
    )


@when(
    parsers.parse('розбирають вивід ip з адресою "{address}" і строком "{lifetime}"')
)
def parse_one(session: Session, address: str, lifetime: str) -> None:
    session.answers["__parsed__"] = json.dumps(
        [
            (a.address, a.dynamic)
            for a in parse_ip_addr(_ip_json((address, "global", int(lifetime))))
        ]
    )


@when("розбирають вивід ip з loopback і link-local адресами")
def parse_skipped(session: Session) -> None:
    out = _ip_json(("127.0.0.1", "host", 4294967295), ("169.254.3.4", "link", 4294967295))
    session.answers["__parsed__"] = json.dumps(
        [(a.address, a.dynamic) for a in parse_ip_addr(out)]
    )


@then(parsers.parse('знайдено адресу "{address}" з ознакою DHCP "{dhcp}"'))
def parsed_found(session: Session, address: str, dhcp: str) -> None:
    assert json.loads(str(session.answers["__parsed__"])) == [[address, dhcp == "так"]]


@then("список адрес порожній")
def parsed_empty(session: Session) -> None:
    assert json.loads(str(session.answers["__parsed__"])) == []


# Теки
@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "srv"


def _folder_answers(session: Session, root: Path, group: str = GROUP) -> None:
    session.answers.update(
        {
            "SLATE_MEDIA_DIR": str(root / "media"),
            "SLATE_DOWNLOADS_DIR": str(root / "downloads"),
            "SLATE_STRM_DIR": str(root / "strm"),
            "SLATE_QBIT_GROUP": group,
        }
    )


@given("теки вже створено з файлом у downloads")
def existing_folders(root: Path) -> None:
    (root / "downloads").mkdir(parents=True)
    (root / "downloads" / "film.mkv").write_text("data")


@when(parsers.parse('запускають крок "folders" з теками в тимчасовій теці'))
def run_folders(session: Session, addresses: list[LanAddress], root: Path) -> None:
    _folder_answers(session, root)
    _run(session, addresses, "folders")


@when('запускають крок "folders" з відносною текою media')
def run_folders_relative(session: Session, addresses: list[LanAddress], root: Path) -> None:
    _folder_answers(session, root)
    session.answers["SLATE_MEDIA_DIR"] = "media"
    _run(session, addresses, "folders")


@when('запускають крок "folders" з невідомою групою qBittorrent')
def run_folders_bad_group(
    session: Session, addresses: list[LanAddress], root: Path
) -> None:
    _folder_answers(session, root, group="немає-такої-групи-slate")
    _run(session, addresses, "folders")


@then("теки media, downloads і strm існують")
def folders_exist(session: Session, root: Path) -> None:
    assert session.error is None
    assert all((root / name).is_dir() for name in ("media", "downloads", "strm"))


@then("кожна тека належить користувачу кроку й групі qBittorrent")
def folders_owned(root: Path) -> None:
    for name in ("media", "downloads", "strm"):
        info = (root / name).stat()
        assert pwd.getpwuid(info.st_uid).pw_name == USER
        assert grp.getgrgid(info.st_gid).gr_name == GROUP


@then("кожна тека має права 2775")
def folders_mode(root: Path) -> None:
    for name in ("media", "downloads", "strm"):
        assert stat.S_IMODE((root / name).stat().st_mode) == 0o2775


@then("у файлі налаштувань задано теки media, downloads і strm")
def folders_saved(session: Session, root: Path) -> None:
    values = session.settings.read()
    assert values["SLATE_MEDIA_DIR"] == str(root / "media")
    assert values["SLATE_DOWNLOADS_DIR"] == str(root / "downloads")
    assert values["SLATE_STRM_DIR"] == str(root / "strm")


@then('у файлі налаштувань "SLATE_QBIT_GROUP" дорівнює групі qBittorrent')
def group_saved(session: Session) -> None:
    assert session.settings.read()["SLATE_QBIT_GROUP"] == GROUP


@then("файл у downloads на місці")
def file_kept(session: Session, root: Path) -> None:
    assert session.error is None
    assert (root / "downloads" / "film.mkv").read_text() == "data"


@then("майстер зупинився з повідомленням про групу")
def group_error(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "немає-такої-групи-slate" in str(session.error)
