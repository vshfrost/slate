"""Кроки для features/setup_jellyfin.feature."""

import grp
import os
import pwd
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.jellyfin import JellyfinApi
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_jellyfin import FakeJellyfinServer

scenarios("features/setup_jellyfin.feature")

USER = pwd.getpwuid(os.getuid()).pw_name
GROUP = grp.getgrgid(os.getgid()).gr_name


@pytest.fixture
def jellyfin() -> FakeJellyfinServer:
    return FakeJellyfinServer()


@given("теки й адреса сервера вже налаштовані")
def configured_folders(session: Session, tmp_path: Path) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(
        "SLATE_LAN_IP=192.168.1.20\n"
        "SLATE_JELLYFIN_PORT=8096\n"
        f"SLATE_MEDIA_DIR={tmp_path}/media\n"
        f"SLATE_STRM_DIR={tmp_path}/strm\n"
        f"SLATE_DOWNLOADS_DIR={tmp_path}/downloads\n"
        f"SLATE_QBIT_GROUP={GROUP}\n"
    )
    session.env_path.chmod(0o600)


@given("Jellyfin ще не налаштований")
def fresh(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.completed = False


@given(
    parsers.parse('Jellyfin уже налаштований: адмін "{admin}" з паролем "{password}"')
)
def already_configured(jellyfin: FakeJellyfinServer, admin: str, password: str) -> None:
    jellyfin.add_user(admin, password)


@given("Jellyfin недоступний")
def unavailable(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.down = True


@given(parsers.parse('у Jellyfin є бібліотека "{name}" на теці "{path}"'))
def existing_library(
    jellyfin: FakeJellyfinServer, tmp_path: Path, name: str, path: str
) -> None:
    jellyfin.libraries[name] = {"kind": "movies", "paths": [f"{tmp_path}/{path}"]}


@given(parsers.parse('у Jellyfin є ключ API застосунку "{app}" зі значенням "{key}"'))
def existing_key(jellyfin: FakeJellyfinServer, app: str, key: str) -> None:
    jellyfin.keys[app] = key


@when(parsers.parse('запускають крок "{name}"'))
def run_step(session: Session, jellyfin: FakeJellyfinServer, name: str) -> None:
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(FakeUfw()),
        jellyfin=JellyfinApi(urlopen=jellyfin.urlopen),
        new_pin=lambda: "482915",
        service_user=USER,
    )
    try:
        Setup(steps, session.prompter(), session.settings).run(name)
    except SetupError as error:
        session.error = error


@then(
    parsers.parse(
        'Jellyfin пройшов стартовий майстер з мовою "{language}" і адміном "{admin}"'
    )
)
def startup_done(
    session: Session, jellyfin: FakeJellyfinServer, language: str, admin: str
) -> None:
    assert session.error is None, session.error
    assert jellyfin.completed
    assert jellyfin.startup["admin"] == admin
    configuration = jellyfin.startup["configuration"]
    assert configuration["UICulture"] == language
    assert configuration["PreferredMetadataLanguage"] == language
    assert jellyfin.startup["remote_access"]["EnableRemoteAccess"] is False


@then(
    parsers.parse(
        'Jellyfin отримав пароль адміна "{password}" лише в запиті створення адміна'
    )
)
def password_sent_once(jellyfin: FakeJellyfinServer, password: str) -> None:
    assert jellyfin.password_sent_on_create == password
    assert jellyfin.calls.count("POST /Startup/User") == 1


@then("стартовий майстер Jellyfin не запускався")
def startup_not_run(session: Session, jellyfin: FakeJellyfinServer) -> None:
    assert session.error is None, session.error
    assert not [call for call in jellyfin.calls if "/Startup/" in call]


@then(parsers.parse('у Jellyfin є бібліотека "{name}" типу "{kind}" на теці "{path}"'))
def has_library(
    session: Session,
    jellyfin: FakeJellyfinServer,
    tmp_path: Path,
    name: str,
    kind: str,
    path: str,
) -> None:
    assert session.error is None, session.error
    assert jellyfin.libraries.get(name) == {
        "kind": kind,
        "paths": [f"{tmp_path}/{path}"],
    }
    assert (tmp_path / path).is_dir()


@then(parsers.parse('у Jellyfin рівно 1 бібліотека "{name}"'))
def one_library(jellyfin: FakeJellyfinServer, name: str) -> None:
    created = [
        call for call in jellyfin.calls if call == "POST /Library/VirtualFolders"
    ]
    assert list(jellyfin.libraries).count(name) == 1
    assert len(created) == 5  # додано лише відсутні, «Фільми» вже була


@then(parsers.parse('у Jellyfin бібліотека "{name}" одна'))
def library_once(jellyfin: FakeJellyfinServer, name: str) -> None:
    assert list(jellyfin.libraries).count(name) == 1


@then(parsers.parse("у Jellyfin створено рівно {count:d} бібліотек"))
def libraries_created(jellyfin: FakeJellyfinServer, count: int) -> None:
    created = [
        call for call in jellyfin.calls if call == "POST /Library/VirtualFolders"
    ]
    assert len(created) == count
    assert len(jellyfin.libraries) == count


@then(parsers.parse('у Jellyfin є ключ API застосунку "{app}"'))
def has_key(session: Session, jellyfin: FakeJellyfinServer, app: str) -> None:
    assert session.error is None, session.error
    assert app in jellyfin.keys


@then("у Jellyfin лише один ключ API")
def single_key(jellyfin: FakeJellyfinServer) -> None:
    assert len(jellyfin.keys) == 1
    assert "POST /Auth/Keys" not in jellyfin.calls


@then(
    parsers.parse('у файлі налаштувань "{key}" дорівнює ключу API застосунку "{app}"')
)
def env_equals_key(
    session: Session, jellyfin: FakeJellyfinServer, key: str, app: str
) -> None:
    assert session.error is None, session.error
    assert session.settings.read()[key] == jellyfin.keys[app]


@then(parsers.parse('у виводі майстра немає ключа API застосунку "{app}"'))
def output_lacks_key(session: Session, jellyfin: FakeJellyfinServer, app: str) -> None:
    assert not any(jellyfin.keys[app] in line for line in session.output)


@then("майстер зупинився з поясненням, що Jellyfin недоступний")
def stopped_unavailable(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "Jellyfin" in str(session.error)
    assert "недоступний" in str(session.error)
