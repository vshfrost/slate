"""Кроки для features/install_units.feature і features/install_env.feature."""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.install.services import ChatChannel, InstallServices, render_units
from bootstrap.cli import main
from tests.support.host import FakeHost
from tests.support.units import parse_unit, values

scenarios("features/install_units.feature")
scenarios("features/install_env.feature")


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


@then(parsers.parse('користувач "{name}" входить лише до власної групи'))
def only_own_group(host: FakeHost, name: str) -> None:
    assert host.groups[name] == {name}


@then(parsers.parse('користувача "{name}" ніхто не створював'))
def user_not_created(host: FakeHost, name: str) -> None:
    assert name not in host.users


@then(parsers.parse('є файли "{names}"'))
def files_exist(host: FakeHost, names: str) -> None:
    for name in names.split(", "):
        assert name in host.files, name


@then(parsers.parse('увімкнено сервіси "{names}"'))
def enabled(host: FakeHost, names: str) -> None:
    assert host.enabled == set(names.split(", "))


@then(parsers.parse('запущено таймер "{name}"'))
def timer_started(host: FakeHost, name: str) -> None:
    assert name in host.started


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


ENV_FILE = "/etc/slate/slate.env"


def state(host: FakeHost) -> tuple[object, ...]:
    return (
        frozenset(host.users),
        dict(host.files),
        dict(host.modes),
        frozenset(host.enabled),
        frozenset(host.disabled),
    )


@pytest.fixture
def after_first_run() -> list[tuple[object, ...]]:
    return []


@given(parsers.parse('є файл налаштувань з вмістом "{content}"'))
def settings_file_exists(host: FakeHost, content: str) -> None:
    host.files[ENV_FILE] = content
    host.modes[ENV_FILE] = 0o640


@when("виконують установлення сервісів двічі")
def install_twice(host: FakeHost, after_first_run: list[tuple[object, ...]]) -> None:
    InstallServices(host).execute("telegram")
    after_first_run.append(state(host))
    InstallServices(host).execute("telegram")


@then(parsers.parse('файл налаштувань має права "{mode}"'))
def settings_file_mode(host: FakeHost, mode: str) -> None:
    assert host.modes[ENV_FILE] == int(mode, 8)


@then(parsers.parse('у файлі налаштувань є рядок "{line}"'))
def settings_file_has_line(host: FakeHost, line: str) -> None:
    assert line in host.files[ENV_FILE].splitlines()


@then(parsers.parse('у файлі налаштувань немає рядка "{line}"'))
def settings_file_lacks_line(host: FakeHost, line: str) -> None:
    assert line not in host.files[ENV_FILE].splitlines()


@then(
    parsers.parse('файл налаштувань лишився з вмістом "{content}" і правами "{mode}"')
)
def settings_file_untouched(host: FakeHost, content: str, mode: str) -> None:
    assert host.files[ENV_FILE] == content
    assert host.modes[ENV_FILE] == int(mode, 8)


@then("після другого запуску все так само, як після першого")
def nothing_duplicated(
    host: FakeHost, after_first_run: list[tuple[object, ...]]
) -> None:
    assert state(host) == after_first_run[0]
    assert host.calls.count("user:slate") == 1
    assert sum(call == f"write:{ENV_FILE}" for call in host.calls) == 1


@then(parsers.parse('юніт воркера містить рядок "{line}"'))
def worker_unit_line(host: FakeHost, line: str) -> None:
    assert line in host.files["/etc/systemd/system/slate-worker.service"].splitlines()


@given("є наявне встановлення slate без перевірки TorrServer")
def older_install(host: FakeHost) -> None:
    host.users.add("slate")
    host.groups["slate"] = {"slate"}
    for name, text in render_units().items():
        if "torrserver-watch" not in name:
            host.files[f"/etc/systemd/system/{name}"] = text
    host.enabled |= {"slate-api.service", "slate-worker.service", "slate-address.timer"}
    host.started.add("slate-address.timer")


@then("юніт перевірки TorrServer працює від root")
def watch_runs_as_root(host: FakeHost) -> None:
    parsed = parse_unit(
        host.files["/etc/systemd/system/slate-torrserver-watch.service"]
    )
    assert values(parsed, "Service", "User") == []


@then("юніти api і worker працюють від slate без підвищення прав")
def api_worker_unprivileged(host: FakeHost) -> None:
    for name in ("slate-api", "slate-worker"):
        text = host.files[f"/etc/systemd/system/{name}.service"]
        parsed = parse_unit(text)
        assert values(parsed, "Service", "User") == ["slate"]
        for word in ("sudo", "systemctl", "polkit", "AmbientCapabilities"):
            assert word not in text, (name, word)
        assert not any(
            v.startswith(("+", "!")) for v in values(parsed, "Service", "ExecStart")
        )


@then("жодного файлу sudoers чи polkit не записано")
def no_privilege_files(host: FakeHost) -> None:
    assert not [
        path
        for path in host.files
        if path.startswith(("/etc/sudoers", "/etc/polkit-1", "/usr/share/polkit-1"))
    ]


_DEBIAN = 'ID=debian\nVERSION_ID="13"\n'


@pytest.fixture
def before() -> list[tuple[object, ...]]:
    return []


@given(parsers.parse('сервер Debian 13 з файлом налаштувань "{content}"'))
def debian_with_settings(
    host: FakeHost, before: list[tuple[object, ...]], content: str
) -> None:
    host.files["/etc/os-release"] = _DEBIAN
    settings_file_exists(host, content)
    before.append(state(host))


@given("сервер Debian 13 без файлу налаштувань")
def debian_without_settings(host: FakeHost, before: list[tuple[object, ...]]) -> None:
    host.files["/etc/os-release"] = _DEBIAN
    before.append(state(host))


@when(parsers.parse('виконують команду "{line}"'), target_fixture="outcome")
def run_command(
    host: FakeHost,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    line: str,
) -> tuple[object, str]:
    monkeypatch.setattr("bootstrap.cli.LinuxHost", lambda: host)
    with pytest.raises(SystemExit) as stopped:
        main(line.removeprefix("slate ").split())
    return stopped.value.code, capsys.readouterr().err


@then(
    parsers.parse('команда відмовила: канал notificator прибрано, виконай "{advice}"')
)
def refused(outcome: tuple[object, str], advice: str) -> None:
    code, errors = outcome
    assert code != 0, errors
    assert "канал notificator прибрано" in errors.lower(), errors
    assert advice in errors


@then("на сервері нічого не змінено")
def nothing_changed(host: FakeHost, before: list[tuple[object, ...]]) -> None:
    assert state(host) == before[0]
