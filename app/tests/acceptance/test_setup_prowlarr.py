"""Кроки для features/setup_prowlarr.feature."""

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
from tests.support.setup import FakeNetwork, FakeUfw, Session

scenarios("features/setup_prowlarr.feature")

CONFIG_XML = "<Config><Port>9696</Port><ApiKey>{key}</ApiKey></Config>"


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


@given("config.xml Prowlarr відсутній")
def config_missing(config_path: Path) -> None:
    config_path.unlink(missing_ok=True)


@given(parsers.parse('Prowlarr приймає ключ "{key}"'))
def prowlarr_accepts(prowlarr: FakeProwlarrApi, key: str) -> None:
    prowlarr.api_key = key


@given(parsers.parse('Prowlarr знає індексатори "{names}"'))
def prowlarr_knows(prowlarr: FakeProwlarrApi, names: str) -> None:
    prowlarr.schemas += [schema(name) for name in names.split(", ")]


@given(parsers.parse('Prowlarr знає приватний індексатор "{name}"'))
def prowlarr_knows_private(prowlarr: FakeProwlarrApi, name: str) -> None:
    prowlarr.schemas.append(schema(name, privacy="private"))


@given("Prowlarr недоступний")
def prowlarr_down(prowlarr: FakeProwlarrApi) -> None:
    prowlarr.down = True


@given(parsers.parse('Prowlarr відхиляє індексатор "{name}" з причиною "{reason}"'))
def prowlarr_refuses(prowlarr: FakeProwlarrApi, name: str, reason: str) -> None:
    prowlarr.refusals[name] = reason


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
    try:
        Setup(steps, session.prompter(), session.settings).run("prowlarr")
    except SetupError as error:
        session.error = error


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


def _tag_id(prowlarr: FakeProwlarrApi, label: str) -> int:
    return int(next(tag["id"] for tag in prowlarr.tags if tag["label"] == label))


@then(parsers.parse('Prowlarr отримував запити лише з ключем "{key}"'))
def only_key(session: Session, prowlarr: FakeProwlarrApi, key: str) -> None:
    assert session.error is None, session.error
    assert prowlarr.keys_seen
    assert set(prowlarr.keys_seen) == {key}


@then("Prowlarr не отримував запитів")
def prowlarr_silent(prowlarr: FakeProwlarrApi) -> None:
    assert prowlarr.keys_seen == []


@then("майстер зупинився з порадою запустити Prowlarr")
def stopped_not_started(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "config.xml" in str(session.error)
    assert "systemctl start prowlarr" in str(session.error)


@then("майстер зупинився з поясненням, що Prowlarr недоступний")
def stopped_unavailable(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "Prowlarr" in str(session.error)
    assert "недоступний" in str(session.error)


@then(parsers.parse('у Prowlarr один проксі FlareSolverr з адресою "{url}"'))
def one_proxy(session: Session, prowlarr: FakeProwlarrApi, url: str) -> None:
    assert session.error is None, session.error
    assert len(prowlarr.proxies) == 1
    proxy = prowlarr.proxies[0]
    assert proxy["implementation"] == "FlareSolverr"
    assert proxy["configContract"] == "FlareSolverrSettings"
    hosts = [f["value"] for f in proxy["fields"] if f["name"] == "host"]
    assert hosts == [url]


@then(parsers.parse('проксі має тег "{label}"'))
def proxy_tagged(prowlarr: FakeProwlarrApi, label: str) -> None:
    assert prowlarr.proxies[0]["tags"] == [_tag_id(prowlarr, label)]


@then(parsers.parse('у Prowlarr один тег "{label}"'))
def one_tag(prowlarr: FakeProwlarrApi, label: str) -> None:
    assert [tag["label"] for tag in prowlarr.tags] == [label]


@then(parsers.parse('у списку для вибору були "{names}"'))
def choices_shown(session: Session, names: str) -> None:
    listing = "\n".join(session.output)
    for name in names.split(", "):
        assert name in listing


@then(parsers.parse('у списку для вибору немає "{name}"'))
def choices_lack(session: Session, name: str) -> None:
    assert session.error is None, session.error
    assert not any(name in line for line in session.output)


@then(parsers.parse('у Prowlarr додано індексатори "{names}"'))
def indexers_added(session: Session, prowlarr: FakeProwlarrApi, names: str) -> None:
    assert session.error is None, session.error
    assert sorted(i["name"] for i in prowlarr.indexers) == sorted(names.split(", "))


@then(parsers.parse('індексатори додано з тегом "{label}"'))
def indexers_tagged(prowlarr: FakeProwlarrApi, label: str) -> None:
    assert prowlarr.indexers
    assert all(i["tags"] == [_tag_id(prowlarr, label)] for i in prowlarr.indexers)


@then("у Prowlarr кожен індексатор один раз")
def indexers_unique(prowlarr: FakeProwlarrApi) -> None:
    names = [i["name"] for i in prowlarr.indexers]
    assert len(names) == len(set(names))
