"""Кроки для features/install_accounting.feature: доповнення обліку диска й мережі."""

import hashlib
from collections.abc import Callable

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.install.artifacts import Artifact
from application.install.run import InstallAll
from application.install.services import InstallServices
from application.ports.host import ArchiveKind
from tests.support.host import FakeHost, accounting_dropin
from tests.support.units import parse_unit, values

scenarios("features/install_accounting.feature")

VERSION = "1.0-test"
ADVICE_MARKER = "sudo systemctl restart "
_DOWNLOADS: dict[str, tuple[str, ArchiveKind]] = {
    "torrserver": ("TorrServer", "file"),
    "prowlarr": ("Prowlarr", "tar.gz"),
    "flaresolverr": ("FlareSolverr", "tar.gz"),
    "dovi-tool": ("dovi_tool", "tar.gz"),
    "jellyfin-key": ("Jellyfin (ключ репозиторію)", "file"),
}
_APT_FILES = (
    "/lib/systemd/system/jellyfin.service",
    "/lib/systemd/system/postgresql@.service",
)


class Run:
    def __init__(self) -> None:
        self.progress: list[list[str]] = []
        self.dropins_before_second: dict[str, str] = {}


@pytest.fixture
def host() -> FakeHost:
    fake = FakeHost()
    fake.files["/etc/os-release"] = 'ID=debian\nVERSION_ID="13"\n'
    return fake


@pytest.fixture
def run() -> Run:
    return Run()


@pytest.fixture
def artifacts(host: FakeHost) -> dict[str, Artifact]:
    result = {}
    for key, (name, archive) in _DOWNLOADS.items():
        data = f"bytes of {name}".encode()
        url = f"https://downloads.test/{key}/{VERSION}"
        host.downloads[url] = data
        result[key] = Artifact(
            name, VERSION, url, hashlib.sha256(data).hexdigest(), archive
        )
    return result


@pytest.fixture
def install(
    host: FakeHost, artifacts: dict[str, Artifact], run: Run
) -> Callable[[], None]:
    def execute() -> None:
        progress: list[str] = []
        run.progress.append(progress)
        InstallAll(host, progress.append, lambda: "Pw-test", artifacts).execute()

    return execute


def _dropins(host: FakeHost) -> dict[str, str]:
    return {
        path: text
        for path, text in host.files.items()
        if path.endswith("10-slate-accounting.conf")
    }


def _advice(progress: list[str]) -> list[str]:
    for line in progress:
        if ADVICE_MARKER in line:
            return line.split(ADVICE_MARKER, 1)[1].split()
    return []


@given("сервер Debian 13")
def debian(host: FakeHost) -> None:
    assert host.files["/etc/os-release"]


@given(
    parsers.parse('apt поставив службу "{path}" з текстом "{text}"'),
)
def apt_unit(host: FakeHost, path: str, text: str) -> None:
    host.files[path] = text.replace("\\n", "\n")


@given("апки вже стоять, а доповнень обліку нема")
def apps_installed_without_accounting(
    host: FakeHost, install: Callable[[], None]
) -> None:
    install()
    for path in _dropins(host):
        del host.files[path]
    host.calls.clear()


@given(parsers.parse('служби працюють без обліку: "{units}"'))
def running_without_accounting(host: FakeHost, units: str) -> None:
    host.running.update(units.split(", "))


@given(parsers.parse('Postgres працює як "{unit}" без обліку'))
def postgres_running(host: FakeHost, unit: str) -> None:
    host.postgres_instances.append(unit)
    host.running.add(unit)


@given(parsers.parse('Postgres працює як "{unit}" у групі "{group}" з обліком'))
def postgres_counting(host: FakeHost, unit: str, group: str) -> None:
    host.postgres_instances.append(unit)
    host.running.add(unit)
    host.counting.add(unit)
    host.slices[unit] = group


@given(parsers.parse('служби працюють з обліком: "{units}"'))
def running_with_accounting(host: FakeHost, units: str) -> None:
    for unit in units.split(", "):
        host.running.add(unit)
        host.counting.add(unit)


@when("виконують slate install")
def install_once(install: Callable[[], None]) -> None:
    install()


@when("виконують slate install ще раз")
def install_again(host: FakeHost, install: Callable[[], None], run: Run) -> None:
    run.dropins_before_second = _dropins(host)
    install()


@when("виконують установлення лише сервісів slate")
def install_slate_only(host: FakeHost) -> None:
    InstallServices(host).execute()


@when(parsers.parse('службу "{unit}" перезапустили'))
def restarted(host: FakeHost, unit: str) -> None:
    host.restart_units((unit,))


@then(parsers.parse('облік диска й мережі ввімкнено для служб "{units}"'))
def accounting_on(host: FakeHost, units: str) -> None:
    for unit in units.split(", "):
        text = host.files.get(accounting_dropin(unit))
        assert text is not None, unit
        parsed = parse_unit(text)
        assert values(parsed, "Service", "IOAccounting") == ["yes"], unit
        assert values(parsed, "Service", "IPAccounting") == ["yes"], unit


@then(
    parsers.parse(
        'доповнення служби "{unit}" містить лише рядки "{lines}" у секції "{section}"'
    )
)
def dropin_only(host: FakeHost, unit: str, lines: str, section: str) -> None:
    text = host.files.get(accounting_dropin(unit))
    assert text is not None, unit
    parsed = parse_unit(text)
    assert list(parsed) == [section]
    assert [f"{k}={v}" for k, v in parsed[section]] == lines.split(", ")


@then(parsers.parse('службу "{path}" не змінено'))
def apt_unit_untouched(host: FakeHost, path: str) -> None:
    assert host.files[path].startswith("[Service]\nExecStart=/usr/bin/")
    assert f"write:{path}" not in host.calls


@then(parsers.parse('slate не писав файлів служб "{names}" напряму'))
def no_direct_writes(host: FakeHost, names: str) -> None:
    for name in names.split(", "):
        assert f"write:/etc/systemd/system/{name}" not in host.calls
        assert f"write:/lib/systemd/system/{name}" not in host.calls


@then(parsers.parse('прогрес містить "{line}"'))
def progress_has(run: Run, line: str) -> None:
    assert line in run.progress[-1]


@then("доповнення обліку не змінилися")
def dropins_same(host: FakeHost, run: Run) -> None:
    assert run.dropins_before_second
    assert _dropins(host) == run.dropins_before_second


@then("жодну службу не перезапущено")
def nothing_restarted(host: FakeHost) -> None:
    assert not [call for call in host.calls if call.startswith("restart:")]


@then(parsers.parse('установлення радить перезапустити служби "{units}"'))
def advises(run: Run, units: str) -> None:
    assert _advice(run.progress[-1]) == units.split(", ")


@then("установлення не радить перезапуск")
def no_advice(run: Run) -> None:
    assert _advice(run.progress[-1]) == []


@then("друга установка не радить перезапуск")
def second_no_advice(run: Run) -> None:
    assert len(run.progress) == 2
    assert _advice(run.progress[-1]) == []
