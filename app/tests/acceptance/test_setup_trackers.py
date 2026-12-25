"""Кроки для features/setup_trackers_*.feature: вибір, додавання й прибирання трекерів у майстрі."""

import copy
import re
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.prowlarr import ProwlarrSetup
from tests.support.prowlarr import FakeProwlarrApi, schema
from tests.support.prowlarr_host import FakeProwlarrService
from tests.support.setup import FakeNetwork, FakeUfw, ListKeys, Session

scenarios(
    "features/setup_trackers_choice.feature",
    "features/setup_trackers_add.feature",
    "features/setup_trackers_accounts.feature",
    "features/setup_trackers_list.feature",
)

CONFIG_XML = "<Config><Port>9696</Port><ApiKey>{key}</ApiKey></Config>"
LIST_HEADING = "Де шукати? Enter — додати позначені."


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    return tmp_path / "prowlarr" / "config.xml"


@pytest.fixture
def prowlarr() -> FakeProwlarrApi:
    return FakeProwlarrApi("")


@given(parsers.parse('config.xml Prowlarr із ключем "{key}"'))
def config_with_key(config_path: Path, key: str) -> None:
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(CONFIG_XML.format(key=key))


@given(parsers.parse('Prowlarr приймає ключ "{key}"'))
def prowlarr_accepts(prowlarr: FakeProwlarrApi, key: str) -> None:
    prowlarr.api_key = key


@given(parsers.parse('Prowlarr знає індексатори "{names}"'))
def prowlarr_knows(prowlarr: FakeProwlarrApi, names: str) -> None:
    prowlarr.schemas += [schema(name) for name in names.split(", ")]


@given(parsers.parse('Prowlarr знає індексатори з акаунтом "{names}"'))
def prowlarr_knows_accounts(prowlarr: FakeProwlarrApi, names: str) -> None:
    prowlarr.schemas += [
        schema(name, privacy="semiPrivate", account=True) for name in names.split(", ")
    ]


@given(parsers.parse('Prowlarr знає приватний індексатор "{name}"'))
def prowlarr_knows_private(prowlarr: FakeProwlarrApi, name: str) -> None:
    prowlarr.schemas.append(schema(name, privacy="private"))


@given(parsers.parse('Prowlarr не знає індексатор "{name}"'))
def prowlarr_forgets(prowlarr: FakeProwlarrApi, name: str) -> None:
    prowlarr.schemas = [s for s in prowlarr.schemas if s["name"] != name]


@given(parsers.parse('Prowlarr уже має індексатори "{names}"'))
def prowlarr_has(prowlarr: FakeProwlarrApi, names: str) -> None:
    for name in names.split(", "):
        template = next(s for s in prowlarr.schemas if s["name"] == name)
        prowlarr.indexers.append(
            {
                **copy.deepcopy(template),
                "id": len(prowlarr.indexers) + 1,
                "enable": True,
                "appProfileId": 1,
            }
        )


@given(parsers.parse('Prowlarr відхиляє індексатор "{name}" з причиною "{reason}"'))
def prowlarr_refuses(prowlarr: FakeProwlarrApi, name: str, reason: str) -> None:
    prowlarr.refusals[name] = reason


@given(parsers.parse('акаунт "{name}" має логін "{user}" і пароль "{password}"'))
def account_valid(
    prowlarr: FakeProwlarrApi, name: str, user: str, password: str
) -> None:
    prowlarr.logins[name] = (user, password)


@given(parsers.parse('людина на питання "{key}" відповідає по черзі: {values}'))
def answers_in_turn(session: Session, key: str, values: str) -> None:
    session.answers[key] = re.findall(r'"([^"]*)"', values)


@given("людина в списку одразу натискає Enter")
def list_enter(session: Session) -> None:
    session.lists.append(ListKeys())


@given(parsers.parse('людина в списку змінює позначки "{names}" і натискає Enter'))
def list_toggle(session: Session, names: str) -> None:
    session.lists.append(ListKeys(toggles=names.split(", ")))


@given(parsers.parse('людина в списку вибирає рядок "{label}"'))
def list_action(session: Session, label: str) -> None:
    session.lists.append(ListKeys(action=label))


@given("людина в списку натискає Ctrl+C")
def list_interrupt(session: Session) -> None:
    session.lists.append(ListKeys(interrupt=True))


def _run(session: Session, prowlarr: FakeProwlarrApi, config_path: Path) -> None:
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(FakeUfw()),
        prowlarr=ProwlarrSetup(
            config_path,
            urlopen=prowlarr.urlopen,
            systemctl=FakeProwlarrService(prowlarr, config_path),
            sleep=lambda _seconds: None,
            attempts=2,
        ),
        new_password=lambda: "generated-prowlarr-password-0001",
    )
    session.error = None
    session.interrupted = False
    try:
        Setup(steps, session.prompter(), session.settings).run("prowlarr")
    except SetupError as error:
        session.error = error
    except KeyboardInterrupt:
        session.interrupted = True


@when('запускають крок "prowlarr"')
def run_prowlarr(
    session: Session, prowlarr: FakeProwlarrApi, config_path: Path
) -> None:
    _run(session, prowlarr, config_path)


@when('запускають крок "prowlarr" ще раз')
def run_prowlarr_again(
    session: Session, prowlarr: FakeProwlarrApi, config_path: Path
) -> None:
    _run(session, prowlarr, config_path)


def _lines(session: Session) -> list[str]:
    return "\n".join(session.output).splitlines()


@then("майстер завершився без помилки")
def finished_cleanly(session: Session) -> None:
    assert session.error is None, session.error


@then("у виводі майстра підряд такі рядки:")
def output_block(session: Session, docstring: str) -> None:
    assert session.error is None, session.error
    lines = _lines(session)
    want = docstring.splitlines()
    assert any(
        lines[start : start + len(want)] == want for start in range(len(lines))
    ), f"нема блоку {want!r} у виводі"


@then(parsers.parse('у виводі майстра є точний рядок "{line}"'))
def output_has_line(session: Session, line: str) -> None:
    assert line in _lines(session)


@then(parsers.parse("список «Де шукати?» показано {count:d} рази"))
def list_shown(session: Session, count: int) -> None:
    assert session.error is None, session.error
    assert _lines(session).count(LIST_HEADING) == count


@then(parsers.parse('у Prowlarr рівно індексатори "{names}"'))
def only_indexers(session: Session, prowlarr: FakeProwlarrApi, names: str) -> None:
    assert session.error is None, session.error
    wanted = sorted(n for n in names.split(", ") if n)
    assert sorted(i["name"] for i in prowlarr.indexers) == wanted


@then("у Prowlarr нема індексаторів")
def no_indexers(prowlarr: FakeProwlarrApi) -> None:
    assert prowlarr.indexers == []


@then("у Prowlarr кожен індексатор один раз")
def indexers_unique(prowlarr: FakeProwlarrApi) -> None:
    names = [i["name"] for i in prowlarr.indexers]
    assert len(names) == len(set(names))


def _tag_id(prowlarr: FakeProwlarrApi, label: str) -> int:
    return int(next(tag["id"] for tag in prowlarr.tags if tag["label"] == label))


@then(parsers.parse('індексатори додано з тегом "{label}"'))
def indexers_tagged(prowlarr: FakeProwlarrApi, label: str) -> None:
    assert prowlarr.indexers
    assert all(i["tags"] == [_tag_id(prowlarr, label)] for i in prowlarr.indexers)


@then(parsers.parse('індексатор "{name}" має тег "{label}"'))
def indexer_tagged(prowlarr: FakeProwlarrApi, name: str, label: str) -> None:
    indexer = next(i for i in prowlarr.indexers if i["name"] == name)
    assert indexer["tags"] == [_tag_id(prowlarr, label)]


def _field(indexer: dict[str, object], name: str) -> object:
    fields = indexer["fields"]
    assert isinstance(fields, list)
    return next(f["value"] for f in fields if f["name"] == name)


@then(
    parsers.parse(
        'у Prowlarr є індексатор "{name}" з логіном "{user}" і паролем "{password}"'
    )
)
def indexer_with_login(
    session: Session, prowlarr: FakeProwlarrApi, name: str, user: str, password: str
) -> None:
    assert session.error is None, session.error
    indexer = next(i for i in prowlarr.indexers if i["name"] == name)
    assert _field(indexer, "username") == user
    assert _field(indexer, "password") == password


@then(parsers.parse('майстер не питав "{key}"'))
def not_asked(session: Session, key: str) -> None:
    assert session.error is None, session.error
    assert key not in session.asked


@then("пароль питали лише з прихованим вводом")
def password_hidden(session: Session) -> None:
    assert session.error is None, session.error
    assert "prowlarr:account:password" in session.hidden
    assert "prowlarr:account:password" not in session.visible


@then(parsers.parse('у файлі налаштувань немає тексту "{text}"'))
def env_lacks_text(session: Session, text: str) -> None:
    assert text not in session.env_path.read_text()


@then("майстер перервано Ctrl+C")
def interrupted(session: Session) -> None:
    assert session.interrupted


def _shown(session: Session, number: int) -> list[str]:
    assert session.error is None, session.error
    assert len(session.shown) >= number, f"показано списків: {len(session.shown)}"
    return session.shown[number - 1]


@then(parsers.parse('перший список показує рядки "{names}"'))
def first_list(session: Session, names: str) -> None:
    assert _shown(session, 1) == names.split(", ")


@then(parsers.parse('другий список показує рядки "{names}"'))
def second_list(session: Session, names: str) -> None:
    assert sorted(_shown(session, 2)) == sorted(names.split(", "))
