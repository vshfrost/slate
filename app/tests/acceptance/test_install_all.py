"""Кроки для features/install_all_*.feature: `slate install` на фейковому сервері."""

import hashlib
from collections import Counter
from dataclasses import dataclass, field

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.install.artifacts import Artifact
from application.install.run import InstallAll, InstallError
from application.ports.host import ArchiveKind, ListeningProcess
from tests.support.host import FakeHost

scenarios("features/install_all_steps.feature")
scenarios("features/install_all_safety.feature")
scenarios("features/install_all_failures.feature")
scenarios("features/install_all_database.feature")

ENV_FILE = "/etc/slate/slate.env"
OS_RELEASE = "/etc/os-release"
VERSION = "1.0-test"
# Ключ у PINNED → (назва, вид архіву).
DOWNLOADS: dict[str, tuple[str, ArchiveKind]] = {
    "torrserver": ("TorrServer", "file"),
    "prowlarr": ("Prowlarr", "tar.gz"),
    "flaresolverr": ("FlareSolverr", "tar.gz"),
    "dovi-tool": ("dovi_tool", "tar.gz"),
    "jellyfin-key": ("Jellyfin (ключ репозиторію)", "file"),
}


@dataclass
class Outcome:
    runs: list[list[str]] = field(default_factory=list)
    error: str | None = None
    files_before: dict[str, str] = field(default_factory=dict)


@pytest.fixture
def host() -> FakeHost:
    return FakeHost()


@pytest.fixture
def password() -> str:
    return "Pw-default-from-server"


@pytest.fixture
def outcome() -> Outcome:
    return Outcome()


@pytest.fixture
def artifacts(host: FakeHost) -> dict[str, Artifact]:
    result: dict[str, Artifact] = {}
    for key, (name, archive) in DOWNLOADS.items():
        data = f"bytes of {name}".encode()
        url = f"https://downloads.test/{key}/{VERSION}"
        host.downloads[url] = data
        result[key] = Artifact(
            name, VERSION, url, hashlib.sha256(data).hexdigest(), archive
        )
    return result


def _run(
    host: FakeHost,
    outcome: Outcome,
    artifacts: dict[str, Artifact],
    password: str,
) -> None:
    progress: list[str] = []
    outcome.runs.append(progress)
    outcome.files_before = dict(host.files)
    outcome.error = None
    try:
        InstallAll(host, progress.append, lambda: password, artifacts).execute()
    except InstallError as error:
        outcome.error = str(error)


@given(parsers.parse("сервер {system}"))
def server(host: FakeHost, system: str) -> None:
    if system == "Debian 13":
        host.files[OS_RELEASE] = 'ID=debian\nVERSION_ID="13"\nVERSION_CODENAME=trixie\n'
    else:
        host.files[OS_RELEASE] = 'ID=ubuntu\nVERSION_ID="24.04"\n'


@given(
    parsers.parse('сервер згенерує пароль бази "{value}"'), target_fixture="password"
)
def generated_password(value: str) -> str:
    return value


@given(parsers.parse('встановлено пакети "{names}"'))
def packages_installed(host: FakeHost, names: str) -> None:
    host.packages.update(names.split(", "))


@given(parsers.parse('встановлення пакета "{name}" падає з "{message}"'))
def package_breaks(host: FakeHost, name: str, message: str) -> None:
    host.broken_packages[name] = message


@given(parsers.parse('користувач "{name}" уже входить до груп "{names}"'))
def user_in_groups(host: FakeHost, name: str, names: str) -> None:
    host.users.add(name)
    host.groups[name] = set(names.split(", "))


@given(parsers.parse('додавання користувача до групи падає з "{message}"'))
def group_breaks(host: FakeHost, message: str) -> None:
    host.broken_groups = message


@given("qbittorrent поставлено раніше: пакет, користувач і юніт без UMask")
def old_qbittorrent(host: FakeHost) -> None:
    host.packages.add("qbittorrent-nox")
    host.users.update({"slate", "qbittorrent"})
    host.groups.update({"slate": {"slate"}, "qbittorrent": {"qbittorrent"}})
    host.files["/etc/systemd/system/qbittorrent-nox.service"] = "[Service]\n"


_FLARESOLVERR_OLD = (
    "xvfb",
    "libdrm2",
    "libwayland-server0",
    "libxcb1",
    "fontconfig-config",
)


def _flaresolverr_installed(host: FakeHost, packages: tuple[str, ...]) -> None:
    host.packages.update(packages)
    host.files["/opt/slate/services/flaresolverr/VERSION"] = VERSION
    host.users.add("flaresolverr")


@given(parsers.parse('FlareSolverr поставлено раніше без пакета "{name}"'))
def flaresolverr_without(host: FakeHost, name: str) -> None:
    _flaresolverr_installed(host, tuple(p for p in _FLARESOLVERR_OLD if p != name))


@given(parsers.parse('сервер віддає для "{name}" файл з іншою сумою'))
def tampered(host: FakeHost, artifacts: dict[str, Artifact], name: str) -> None:
    (artifact,) = (a for a in artifacts.values() if a.name == name)
    host.downloads[artifact.url] = b"not what was pinned"


@given(parsers.parse('сервер не віддає "{name}"'))
def unreachable(host: FakeHost, artifacts: dict[str, Artifact], name: str) -> None:
    (artifact,) = (a for a in artifacts.values() if a.name == name)
    del host.downloads[artifact.url]


@given(parsers.parse('порт {port:d} слухає процес "{name}" з pid {pid:d}'))
def port_taken(host: FakeHost, port: int, name: str, pid: int) -> None:
    host.listening[port] = ListeningProcess(name, pid)


@given(
    parsers.parse(
        'порти від {first:d} до {last:d} слухає процес "{name}" з pid {pid:d}'
    )
)
def ports_taken(host: FakeHost, first: int, last: int, name: str, pid: int) -> None:
    for port in range(first, last + 1):
        host.listening[port] = ListeningProcess(name, pid)


@given(parsers.parse('з файлу налаштувань прибрано "{key}"'))
def setting_removed(host: FakeHost, key: str) -> None:
    lines = host.files[ENV_FILE].splitlines()
    host.files[ENV_FILE] = "".join(
        f"{line}\n" for line in lines if not line.startswith(f"{key}=")
    )


@given(parsers.parse("порт {port:d} звільнився"))
def port_released(host: FakeHost, port: int) -> None:
    del host.listening[port]


@then(
    parsers.parse("юніт qBittorrent запускає веб-інтерфейс на порту {port:d}"),
)
def qbittorrent_unit_port(host: FakeHost, outcome: Outcome, port: int) -> None:
    assert outcome.error is None, outcome.error
    unit = host.files["/etc/systemd/system/qbittorrent-nox.service"]
    assert f"--webui-port={port}" in unit.split(), unit


@given(parsers.parse('SQL падає з "{message}"'))
def sql_breaks(host: FakeHost, message: str) -> None:
    host.broken_sql = message


@given(parsers.parse('база "{name}" уже є'))
def database_exists(host: FakeHost, name: str) -> None:
    assert name == "slate"
    host.database_exists = True


@given(parsers.parse('є файл налаштувань з вмістом "{content}"'))
def settings_file(host: FakeHost, content: str) -> None:
    host.files[ENV_FILE] = content + "\n"
    host.modes[ENV_FILE] = 0o600


@given("виконують slate install")
@when("виконують slate install")
def install(
    host: FakeHost,
    outcome: Outcome,
    artifacts: dict[str, Artifact],
    password: str,
) -> None:
    _run(host, outcome, artifacts, password)


@when("виконують slate install двічі")
def install_twice(
    host: FakeHost,
    outcome: Outcome,
    artifacts: dict[str, Artifact],
    password: str,
) -> None:
    _run(host, outcome, artifacts, password)
    _run(host, outcome, artifacts, password)


@when("помилку усунули й виконують slate install знову")
def install_again(
    host: FakeHost,
    outcome: Outcome,
    artifacts: dict[str, Artifact],
    password: str,
) -> None:
    host.broken_packages.clear()
    host.broken_groups = None
    _run(host, outcome, artifacts, password)


@then(parsers.parse('прогрес містить "{line}"'))
def progress_has(outcome: Outcome, line: str) -> None:
    assert any(line in item for item in outcome.runs[-1]), outcome.runs[-1]


@then(parsers.parse('прогрес другого запуску містить "{line}"'))
def second_progress_has(outcome: Outcome, line: str) -> None:
    assert any(line in item for item in outcome.runs[-1]), outcome.runs[-1]


@then(parsers.parse('прогрес містить по порядку "{lines}"'))
def progress_in_order(outcome: Outcome, lines: str) -> None:
    progress = outcome.runs[-1]
    position = 0
    for wanted in lines.split(", "):
        position = next(
            (i for i in range(position, len(progress)) if wanted in progress[i]),
            -1,
        )
        assert position >= 0, f"{wanted!r} немає по порядку в {progress}"


@then(parsers.parse('встановлено пакети "{names}"'))
def packages_present(host: FakeHost, names: str) -> None:
    assert set(names.split(", ")) <= host.packages


@then(parsers.parse('пакет "{name}" не ставився'))
def package_not_installed(host: FakeHost, name: str) -> None:
    assert f"install:{name}" not in host.calls


@then(parsers.parse('пакет "{name}" ставився один раз'))
def package_installed_once(host: FakeHost, name: str) -> None:
    assert host.calls.count(f"install:{name}") == 1


@then("кожен пакет і кожне завантаження ставилися один раз")
def nothing_twice(host: FakeHost) -> None:
    counted = Counter(
        call
        for call in host.calls
        if call.startswith(("install:", "fetch:", "unpack:"))
    )
    assert counted
    assert {call for call, times in counted.items() if times > 1} == set()


@then(parsers.parse('пакети "{names}" поставлено до запуску "{unit}"'))
def packages_before_start(host: FakeHost, names: str, unit: str) -> None:
    assert f"start:{unit}" in host.calls, unit
    started = host.calls.index(f"start:{unit}")
    for name in names.split(", "):
        assert f"install:{name}" in host.calls, name
        assert host.calls.index(f"install:{name}") < started, name


@then(parsers.parse('пакети "{names}" поставлено до перезапуску "{unit}"'))
def packages_before_restart(host: FakeHost, names: str, unit: str) -> None:
    assert f"restart:{unit}" in host.calls, unit
    restarted = host.calls.index(f"restart:{unit}")
    for name in names.split(", "):
        assert f"install:{name}" in host.calls, name
        assert host.calls.index(f"install:{name}") < restarted, name


@then(parsers.parse('сервіс "{unit}" перезапущено один раз'))
def unit_restarted_once(host: FakeHost, unit: str) -> None:
    assert host.calls.count(f"restart:{unit}") == 1


@then(parsers.parse('сервіс "{unit}" не перезапускався'))
def unit_not_restarted(host: FakeHost, unit: str) -> None:
    assert f"restart:{unit}" not in host.calls


@then(parsers.parse('сервіс "{unit}" не запускався'))
def unit_not_started(host: FakeHost, unit: str) -> None:
    assert f"start:{unit}" not in host.calls
    assert unit not in host.started


@then(parsers.parse('файл "{path}" не записано'))
def file_not_written(host: FakeHost, path: str) -> None:
    assert path not in host.files


@then(parsers.parse('файл "{path}" записано'))
def file_written(host: FakeHost, path: str) -> None:
    assert path in host.files


@then(parsers.parse('користувач "{name}" входить до груп "{names}"'))
def user_has_groups(host: FakeHost, name: str, names: str) -> None:
    assert host.groups[name] == set(names.split(", "))


@then(parsers.parse('користувача "{user}" додавали до групи "{group}" один раз'))
def added_once(host: FakeHost, user: str, group: str) -> None:
    assert host.calls.count(f"group:{user}:{group}") == 1


@then(parsers.parse('користувача "{user}" до групи "{group}" не додавали'))
def not_added(host: FakeHost, user: str, group: str) -> None:
    assert f"group:{user}:{group}" not in host.calls


@then(
    parsers.parse('користувача "{user}" додано до групи "{group}" до запуску "{unit}"')
)
def added_before_start(host: FakeHost, user: str, group: str, unit: str) -> None:
    assert f"start:{unit}" in host.calls
    assert f"group:{user}:{group}" in host.calls
    assert host.calls.index(f"group:{user}:{group}") < host.calls.index(f"start:{unit}")


@then(parsers.parse('юніт "{path}" містить рядок "{line}"'))
def unit_has_line(host: FakeHost, path: str, line: str) -> None:
    assert line in (host.files[path]).splitlines()


@then(parsers.parse('є файли "{names}"'))
def files_exist(host: FakeHost, names: str) -> None:
    for name in names.split(", "):
        assert name in host.files, name


@then(parsers.parse('увімкнено й запущено сервіси "{names}"'))
def enabled_and_started(host: FakeHost, names: str) -> None:
    wanted = set(names.split(", "))
    assert wanted <= host.enabled
    assert wanted <= host.started


@then(
    parsers.parse(
        'юніт "{name}" записано, потім перечитано, потім увімкнено й запущено'
    )
)
def unit_order(host: FakeHost, name: str) -> None:
    calls = host.calls
    written = calls.index(f"write:/etc/systemd/system/{name}")
    reloaded = next(i for i, c in enumerate(calls) if c == "reload" and i > written)
    enabled_at = calls.index(f"enable:{name}")
    started_at = calls.index(f"start:{name}")
    assert written < reloaded < enabled_at < started_at


@then(parsers.parse('є користувачі з теками "{pairs}"'))
def users_with_homes(host: FakeHost, pairs: str) -> None:
    for pair in pairs.split(", "):
        user, _, home = pair.partition(":")
        assert user in host.users, user
        assert host.homes[user] == home, user


@then(parsers.parse('розпаковано в "{paths}"'))
def unpacked_into(host: FakeHost, paths: str) -> None:
    assert set(paths.split(", ")) <= set(host.unpacked)


@then(
    parsers.parse(
        'файл версії "{path}" має вміст "{content}" і записаний після запуску сервісу'
    )
)
def version_marker_last(host: FakeHost, path: str, content: str) -> None:
    assert host.files[path] == content
    assert host.calls.index(f"write:{path}") > host.calls.index(
        "start:torrserver.service"
    )


@then(parsers.parse('джерело Jellyfin містить рядок "{line}"'))
def jellyfin_source_has(host: FakeHost, line: str) -> None:
    text = host.files["/etc/apt/sources.list.d/jellyfin.sources"]
    assert line in text.splitlines()


@then('джерело Jellyfin записано й оновлено до встановлення пакета "jellyfin"')
def jellyfin_source_before_package(host: FakeHost) -> None:
    calls = host.calls
    assert (
        calls.index("write:/etc/apt/sources.list.d/jellyfin.sources")
        < calls.index("run:apt-get")
        < calls.index("install:jellyfin")
    )


@then(parsers.parse('встановлення зупинено з повідомленням, що містить "{text}"'))
def stopped_with(outcome: Outcome, text: str) -> None:
    assert outcome.error is not None, "установлення не зупинялося"
    assert text in outcome.error, outcome.error


@then(parsers.parse('повідомлення про зупинку містить "{text}"'))
def stop_message_has(outcome: Outcome, text: str) -> None:
    assert outcome.error is not None, "установлення не зупинялося"
    assert text in outcome.error, outcome.error


@then("на сервері нічого не змінено")
def nothing_changed(host: FakeHost, outcome: Outcome) -> None:
    assert host.calls == []
    assert host.users == set()
    assert host.packages == set()
    assert host.files == outcome.files_before


@then(parsers.parse('нічого з "{path}" не записано й користувача "{user}" не створено'))
def nothing_of_service(host: FakeHost, path: str, user: str) -> None:
    assert not [name for name in host.files if name.startswith(path + "/")]
    assert not [name for name in host.unpacked if name.startswith(path)]
    assert user not in host.users


@then(parsers.parse('від користувача postgres виконано SQL з "{text}"'))
def sql_run_as_postgres(host: FakeHost, text: str) -> None:
    assert any(text in sql for sql in host.stdins), host.stdins
    assert any(
        command[:4] == ("runuser", "-u", "postgres", "--") for command in host.commands
    )


@then(parsers.parse('від користувача postgres виконано команду з "{text}"'))
def command_run_as_postgres(host: FakeHost, text: str) -> None:
    assert any(
        command[:4] == ("runuser", "-u", "postgres", "--") and text in " ".join(command)
        for command in host.commands
    ), host.commands


@then("SQL не виконувався")
def no_sql(host: FakeHost) -> None:
    assert host.stdins == []


@then("команди CREATE DATABASE не було")
def no_create_database(host: FakeHost) -> None:
    assert not any("CREATE DATABASE" in " ".join(c) for c in host.commands)


@then(parsers.parse('у файлі налаштувань є рядок "{line}"'))
def settings_has(host: FakeHost, line: str) -> None:
    assert line in host.files[ENV_FILE].splitlines()


@then(parsers.parse('у файлі налаштувань немає рядка "{line}"'))
def settings_lacks(host: FakeHost, line: str) -> None:
    assert line not in host.files[ENV_FILE].splitlines()


@then(parsers.parse('файл налаштувань має права "{mode}"'))
def settings_mode(host: FakeHost, mode: str) -> None:
    assert host.modes[ENV_FILE] == int(mode, 8)


@then("пароля немає в прогресі, у командах і в інших файлах")
def password_nowhere_else(host: FakeHost, outcome: Outcome, password: str) -> None:
    for run in outcome.runs:
        assert not [line for line in run if password in line]
    assert outcome.error is None or password not in outcome.error
    assert not [c for c in host.commands if any(password in part for part in c)]
    assert not [
        path
        for path, text in host.files.items()
        if path != ENV_FILE and password in text
    ]
    assert not [call for call in host.calls if password in call]


@then("пароль переданий лише через stdin одного виклику SQL")
def password_only_in_stdin(host: FakeHost, password: str) -> None:
    assert len([sql for sql in host.stdins if password in sql]) == 1
