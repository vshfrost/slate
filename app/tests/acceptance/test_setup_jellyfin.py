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


SLATE_LIBRARIES = (
    "Фільми",
    "Серіали",
    "Фільми (.strm)",
    "Серіали (.strm)",
    "Фільми (скачані)",
    "Серіали (скачані)",
)
OWN_SETTINGS = {
    "AudioLanguagePreference": "ukr",
    "SubtitleLanguagePreference": "eng",
    "SubtitleMode": "Always",
    "PlayDefaultAudioTrack": False,
    "GroupedFolders": [],
    "OrderedViews": ["view-b", "view-a"],
}


@pytest.fixture
def library_snapshot() -> dict[str, dict[str, object]]:
    return {}


def _grouped(jellyfin: FakeJellyfinServer, name: str) -> list[str]:
    return list(jellyfin.users[name]["Configuration"]["GroupedFolders"])


@given("у Jellyfin вже є всі шість бібліотек slate")
def all_libraries_exist(
    jellyfin: FakeJellyfinServer,
    tmp_path: Path,
    library_snapshot: dict[str, dict[str, object]],
) -> None:
    for index, name in enumerate(SLATE_LIBRARIES):
        root = ("media", "strm", "downloads")[index // 2]
        sub = "movies" if index % 2 == 0 else "shows"
        (tmp_path / root / sub).mkdir(parents=True, exist_ok=True)
        jellyfin.libraries[name] = {
            "kind": "movies" if index % 2 == 0 else "tvshows",
            "paths": [f"{tmp_path}/{root}/{sub}"],
        }
    library_snapshot.update(
        {name: dict(library) for name, library in jellyfin.libraries.items()}
    )


@given(
    parsers.parse(
        'у Jellyfin є користувач "{name}" з паролем "{password}" без групування'
    )
)
def plain_user(jellyfin: FakeJellyfinServer, name: str, password: str) -> None:
    jellyfin.add_plain_user(name, password)


@given(
    parsers.parse(
        'у Jellyfin є користувач "{name}" з паролем "{password}" і своїми налаштуваннями'
    )
)
def user_with_settings(jellyfin: FakeJellyfinServer, name: str, password: str) -> None:
    jellyfin.add_plain_user(name, password, OWN_SETTINGS)


@given(parsers.parse('у Jellyfin є власні бібліотеки людини "{first}" і "{second}"'))
def own_libraries(
    jellyfin: FakeJellyfinServer, tmp_path: Path, first: str, second: str
) -> None:
    for name in (first, second):
        jellyfin.libraries[name] = {"kind": "movies", "paths": [f"{tmp_path}/{name}"]}


@given(parsers.parse('користувач "{name}" уже групує власну бібліотеку "{library}"'))
def user_groups_own(jellyfin: FakeJellyfinServer, name: str, library: str) -> None:
    jellyfin.add_plain_user(
        name,
        "111111",
        {**OWN_SETTINGS, "GroupedFolders": [jellyfin.item_id(library)]},
    )


@given("Jellyfin не приймає налаштування користувачів")
def refuses_configuration(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.fail_user_configuration = True


@given("Jellyfin старіший: налаштування й пароль за адресою з id користувача")
def legacy_routes(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.legacy_password_route = True


@then(parsers.parse('у користувача "{name}" згруповано рівно шість бібліотек slate'))
def grouped_six(session: Session, jellyfin: FakeJellyfinServer, name: str) -> None:
    assert session.error is None, session.error
    assert sorted(_grouped(jellyfin, name)) == sorted(
        jellyfin.item_id(library) for library in SLATE_LIBRARIES
    )


@then(
    parsers.parse(
        'у користувача "{name}" згруповано шість бібліотек slate і власну "{own}"'
    )
)
def grouped_six_and_own(
    session: Session, jellyfin: FakeJellyfinServer, name: str, own: str
) -> None:
    assert session.error is None, session.error
    assert sorted(_grouped(jellyfin, name)) == sorted(
        [
            *(jellyfin.item_id(library) for library in SLATE_LIBRARIES),
            jellyfin.item_id(own),
        ]
    )


@then(parsers.parse('власна бібліотека "{own}" у користувача "{name}" не згрупована'))
def own_not_grouped(jellyfin: FakeJellyfinServer, own: str, name: str) -> None:
    assert jellyfin.item_id(own) not in _grouped(jellyfin, name)


@then("бібліотеки Jellyfin не змінились")
def libraries_unchanged(
    jellyfin: FakeJellyfinServer, library_snapshot: dict[str, dict[str, object]]
) -> None:
    assert jellyfin.libraries == library_snapshot
    assert "POST /Library/VirtualFolders" not in jellyfin.calls


@then(parsers.parse('пароль користувача "{name}" лишився "{password}"'))
def password_kept(jellyfin: FakeJellyfinServer, name: str, password: str) -> None:
    assert jellyfin.can_sign_in(name, password)


@then(parsers.parse('налаштування користувача "{name}" записано рівно {count:d} раз'))
def written_times(jellyfin: FakeJellyfinServer, name: str, count: int) -> None:
    assert jellyfin.configuration_posts.count(name) == count


@then(parsers.parse('решта налаштувань користувача "{name}" не змінилась'))
def rest_kept(jellyfin: FakeJellyfinServer, name: str) -> None:
    current = dict(jellyfin.users[name]["Configuration"])
    current.pop("GroupedFolders")
    expected = {k: v for k, v in OWN_SETTINGS.items() if k != "GroupedFolders"}
    assert current == expected


@then(parsers.parse('налаштування користувача "{name}" не змінились'))
def configuration_unchanged(jellyfin: FakeJellyfinServer, name: str) -> None:
    assert (
        jellyfin.users[name]["Configuration"] == jellyfin.initial_configurations[name]
    )
    assert name not in jellyfin.configuration_posts


@then('налаштування записано лише користувачу "tv"')
def only_tv_written(jellyfin: FakeJellyfinServer) -> None:
    assert jellyfin.configuration_posts
    assert set(jellyfin.configuration_posts) == {"tv"}


@then(parsers.parse('у Jellyfin є користувач "{name}"'))
def user_exists(jellyfin: FakeJellyfinServer, name: str) -> None:
    assert name in jellyfin.users
