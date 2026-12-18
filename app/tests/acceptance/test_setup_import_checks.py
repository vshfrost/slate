"""Кроки для features/setup_import_checks.feature: що перевіряє крок `import` до запуску імпорту."""

import shutil
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import ChatPerson
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_import import FakeLegacyImport

scenarios("features/setup_import_checks.feature")

SAMPLES = Path(__file__).resolve().parents[1] / "support" / "legacy"


@pytest.fixture
def legacy() -> FakeLegacyImport:
    return FakeLegacyImport()


@pytest.fixture
def folder(tmp_path: Path, session: Session) -> Path:
    path = tmp_path / "old-agent"
    session.answers["IMPORT_FOLDER"] = str(path)
    return path


@given("тека старого агента з прикладовими файлами")
def samples(folder: Path) -> None:
    shutil.copytree(SAMPLES, folder)


@given("тека старого агента порожня")
def empty_folder(folder: Path) -> None:
    shutil.rmtree(folder)
    folder.mkdir()


@given("тека старого агента не існує")
def missing_folder(folder: Path) -> None:
    shutil.rmtree(folder)


@given("у теці старого агента порожній лист очікування")
def empty_waitlist(folder: Path) -> None:
    (folder / "waitlist.json").write_text("[]", encoding="utf-8")


@given(
    parsers.parse(
        'у чаті є люди "{first}" з id "{first_id}" і "{second}" з id "{second_id}"'
    )
)
def people(
    legacy: FakeLegacyImport, first: str, first_id: str, second: str, second_id: str
) -> None:
    legacy.people = [ChatPerson(first, first_id), ChatPerson(second, second_id)]


@given("у чаті нікого немає")
def nobody(legacy: FakeLegacyImport) -> None:
    legacy.people = []


@when('запускають крок "import"')
def run_import(session: Session, legacy: FakeLegacyImport) -> None:
    steps = build_steps(
        FakeNetwork([]), LocalFolders(), UfwFirewall(FakeUfw()), legacy=legacy
    )
    try:
        Setup(steps, session.prompter(), session.settings).run("import")
    except SetupError as error:
        session.error = error


@then("імпорт не запускався")
def not_launched(legacy: FakeLegacyImport) -> None:
    assert legacy.launches == []


@then(parsers.parse('майстер зупинився з поясненням, що шукали "{what}"'))
def stopped_on_folder(session: Session, what: str) -> None:
    assert isinstance(session.error, SetupError)
    assert all(part in str(session.error) for part in what.split(", "))


@then("майстер зупинився з порадою написати в групу")
def stopped_no_people(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "напиши" in str(session.error)
    assert "групу" in str(session.error)


@then("імпорт запущено без явних зіставлень")
def launched_without_users(session: Session, legacy: FakeLegacyImport) -> None:
    assert session.error is None, session.error
    [launch] = legacy.launches
    assert launch.users == {}


@then(parsers.parse('імпорт запущено із зіставленням "{old}" з id "{chat_id}"'))
def launched_with_user(
    session: Session, legacy: FakeLegacyImport, old: str, chat_id: str
) -> None:
    assert session.error is None, session.error
    [launch] = legacy.launches
    assert launch.users == {old: chat_id}


@then(parsers.parse('імпорт запущено з власником листа "{owner}"'))
def launched_with_owner(session: Session, legacy: FakeLegacyImport, owner: str) -> None:
    assert session.error is None, session.error
    [launch] = legacy.launches
    assert launch.waitlist_owner == owner


@then("імпорт запущено без власника листа")
def launched_without_owner(session: Session, legacy: FakeLegacyImport) -> None:
    assert session.error is None, session.error
    [launch] = legacy.launches
    assert launch.waitlist_owner is None
