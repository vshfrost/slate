"""Кроки для features/install_units.feature і features/install_env.feature."""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.install.services import ChatChannel, InstallServices
from tests.support.host import FakeHost

scenarios("features/install_units.feature")


@pytest.fixture
def host() -> FakeHost:
    return FakeHost()


@given(parsers.parse('системний користувач "{name}" уже є'))
def user_exists(host: FakeHost, name: str) -> None:
    host.users.add(name)


@when("виконують установлення сервісів")
def install(host: FakeHost) -> None:
    InstallServices(host).execute()


@when(parsers.parse('виконують установлення сервісів для каналу "{channel}"'))
def install_for_channel(host: FakeHost, channel: ChatChannel) -> None:
    InstallServices(host).execute(channel)


@then(parsers.parse('є системний користувач "{name}"'))
def user_created(host: FakeHost, name: str) -> None:
    assert name in host.users


@then(parsers.parse('є файли "{names}"'))
def files_exist(host: FakeHost, names: str) -> None:
    for name in names.split(", "):
        assert name in host.files, name


@then(parsers.parse('увімкнено сервіси "{names}"'))
def enabled(host: FakeHost, names: str) -> None:
    assert host.enabled == set(names.split(", "))


@then(parsers.parse('вимкнено сервіси "{names}"'))
def disabled(host: FakeHost, names: str) -> None:
    assert host.disabled == set(names.split(", "))


@then("юніти записано, потім перечитано, потім увімкнено")
def units_loaded_before_enabling(host: FakeHost) -> None:
    last_write = max(
        i for i, call in enumerate(host.calls) if call.startswith("write:/etc/systemd")
    )
    reload_at = host.calls.index("reload")
    first_enable = min(
        i for i, call in enumerate(host.calls) if call.startswith("enable:")
    )
    assert last_write < reload_at < first_enable
