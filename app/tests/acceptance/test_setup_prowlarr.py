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


@given(parsers.parse('Prowlarr відповідає 400 на FlareSolverr: "{text}"'))
def proxy_refuses(prowlarr: FakeProwlarrApi, text: str) -> None:
    prowlarr.proxy_refusal = [{"propertyName": "host", "errorMessage": text}]


@given("Prowlarr відповідає 400 на FlareSolverr без тексту")
def proxy_refuses_silently(prowlarr: FakeProwlarrApi) -> None:
    prowlarr.proxy_refusal = {"status": 400}


@given(parsers.parse("Prowlarr перевіряє FlareSolverr {seconds:d} секунд"))
def proxy_slow(prowlarr: FakeProwlarrApi, seconds: int) -> None:
    prowlarr.proxy_delay = float(seconds)


@given("Prowlarr недоступний")
def prowlarr_down(prowlarr: FakeProwlarrApi) -> None:
    prowlarr.down = True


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
    except Exception as error:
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


_ADVICE = ("journalctl -u flaresolverr -n 50", "slate setup prowlarr")


@then(
    parsers.parse('майстер зупинився з причиною "{reason}" і порадою про FlareSolverr')
)
def stopped_with_reason(session: Session, reason: str) -> None:
    assert isinstance(session.error, SetupError), repr(session.error)
    assert reason in str(session.error)
    assert all(advice in str(session.error) for advice in _ADVICE)


@then("майстер зупинився з порадою про FlareSolverr")
def stopped_with_advice(session: Session) -> None:
    assert isinstance(session.error, SetupError), repr(session.error)
    assert all(advice in str(session.error) for advice in _ADVICE)


@then(
    parsers.parse("майстер зупинився з кодом HTTP {code:d} і порадою про FlareSolverr")
)
def stopped_with_code(session: Session, code: int) -> None:
    assert isinstance(session.error, SetupError), repr(session.error)
    assert f"HTTP {code}" in str(session.error)
    assert all(advice in str(session.error) for advice in _ADVICE)


@then(parsers.parse('помилка майстра не містить "{text}"'))
def error_lacks(session: Session, text: str) -> None:
    assert isinstance(session.error, SetupError), repr(session.error)
    assert text not in str(session.error)


@then("у Prowlarr нема проксі")
def no_proxy(prowlarr: FakeProwlarrApi) -> None:
    assert prowlarr.proxies == []


@then(
    parsers.parse(
        "запити до Prowlarr, крім підключення FlareSolverr, мали ліміт {seconds:d} секунд"
    )
)
def other_timeouts(session: Session, prowlarr: FakeProwlarrApi, seconds: int) -> None:
    assert session.error is None, session.error
    others = {
        route: limits
        for route, limits in prowlarr.timeouts.items()
        if route != ("POST", "indexerProxy")
    }
    assert others
    assert all(limit == seconds for limits in others.values() for limit in limits)


@then(parsers.parse("підключення FlareSolverr чекало щонайменше {seconds:d} секунд"))
def proxy_wait(prowlarr: FakeProwlarrApi, seconds: int) -> None:
    limits = prowlarr.timeouts[("POST", "indexerProxy")]
    assert limits
    assert all(limit is not None and limit >= seconds for limit in limits)
