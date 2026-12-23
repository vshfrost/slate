"""Кроки для features/prowlarr_closed.feature."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import FirewallRule
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.prowlarr import ProwlarrSetup
from tests.support.prowlarr import FakeProwlarrApi, schema
from tests.support.prowlarr_host import (
    API_KEY,
    FakeProwlarrService,
    bind_in,
    write_config,
)
from tests.support.setup import FakeNetwork, FakeUfw, Session

scenarios("features/prowlarr_closed.feature")

PASSWORD_KEY = "SLATE_PROWLARR_PASSWORD"  # noqa: S105 — назва ключа, не секрет
MIN_PASSWORD = 20


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    return tmp_path / "prowlarr" / "config.xml"


@pytest.fixture
def prowlarr() -> FakeProwlarrApi:
    api = FakeProwlarrApi(API_KEY)
    api.schemas = [schema("YTS")]
    return api


@pytest.fixture
def service(prowlarr: FakeProwlarrApi, config_path: Path) -> FakeProwlarrService:
    return FakeProwlarrService(prowlarr, config_path)


@pytest.fixture
def ufw() -> FakeUfw:
    return FakeUfw()


@pytest.fixture
def remembered() -> list[str]:
    return []


@given(
    parsers.parse('config.xml Prowlarr із ключем "{key}" без адреси прослуховування')
)
def config_without_bind(config_path: Path, key: str) -> None:
    write_config(config_path, bind=None, key=key)


@given(parsers.parse('Prowlarr приймає ключ "{key}"'))
def prowlarr_accepts(prowlarr: FakeProwlarrApi, key: str) -> None:
    prowlarr.api_key = key


@given("ufw вимкнений")
def ufw_off(ufw: FakeUfw) -> None:
    ufw.active = False


@given(parsers.parse('ufw уже дозволяє порт {port:d} з "{source}"'))
def ufw_has(ufw: FakeUfw, port: int, source: str) -> None:
    ufw.rules.append(FirewallRule(source, port))


@given("Prowlarr слухає на всіх адресах")
def listens_everywhere(prowlarr: FakeProwlarrApi, config_path: Path) -> None:
    write_config(config_path, bind="*")
    prowlarr.listening = "*"


@given(parsers.parse('у Prowlarr уже є свій вхід "{user}" з паролем "{password}"'))
def own_login(prowlarr: FakeProwlarrApi, user: str, password: str) -> None:
    prowlarr.set_own_login(user, password)


def _run(
    session: Session,
    prowlarr: FakeProwlarrApi,
    service: FakeProwlarrService,
    config_path: Path,
    ufw: FakeUfw,
) -> None:
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(ufw),
        prowlarr=ProwlarrSetup(
            config_path,
            urlopen=prowlarr.urlopen,
            systemctl=service,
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
@when('запускають крок "prowlarr" ще раз')
def run_prowlarr(
    session: Session,
    prowlarr: FakeProwlarrApi,
    service: FakeProwlarrService,
    config_path: Path,
    ufw: FakeUfw,
) -> None:
    _run(session, prowlarr, service, config_path, ufw)


@when("запам'ятовують пароль із файлу налаштувань")
def remember_password(session: Session, remembered: list[str]) -> None:
    remembered.append(session.settings.read().get(PASSWORD_KEY, ""))


@then(parsers.parse('у config.xml Prowlarr адреса "{address}"'))
def config_bind(session: Session, config_path: Path, address: str) -> None:
    assert session.error is None, session.error
    assert bind_in(config_path) == address


@then("Prowlarr перезапущено один раз")
def restarted_once(service: FakeProwlarrService) -> None:
    assert service.restarts == 1


@then(parsers.parse('Prowlarr слухає лише "{address}"'))
def listens_only(prowlarr: FakeProwlarrApi, address: str) -> None:
    assert prowlarr.listening == address


@then("Prowlarr слухає на всіх адресах")
def listens_all(session: Session, prowlarr: FakeProwlarrApi, config_path: Path) -> None:
    assert session.error is None, session.error
    assert prowlarr.listening == "*"
    assert bind_in(config_path) == "*"


@then(parsers.parse('Prowlarr вимагає вхід за формою з логіном "{user}"'))
def forms_login(session: Session, prowlarr: FakeProwlarrApi, user: str) -> None:
    assert session.error is None, session.error
    config = prowlarr.host_config
    assert config["authenticationMethod"] == "forms"
    assert config["authenticationRequired"] == "enabled"
    assert config["username"] == user
    assert session.settings.read().get("SLATE_PROWLARR_USER") == user


@then("пароль у Prowlarr збігається з паролем у файлі налаштувань")
def password_matches(session: Session, prowlarr: FakeProwlarrApi) -> None:
    saved = session.settings.read().get(PASSWORD_KEY)
    assert saved
    assert prowlarr.host_config["password"] == saved


@then(parsers.parse("пароль довший за {size:d} символів"))
def password_long(session: Session, size: int) -> None:
    assert len(session.settings.read().get(PASSWORD_KEY, "")) > size
    assert size == MIN_PASSWORD


@then(parsers.parse('майстер питав лише "{first}" і "{second}"'))
def asked_only(session: Session, first: str, second: str) -> None:
    assert set(session.asked) == {first, second}


@then("пароль не потрапив у вивід майстра")
def password_not_printed(session: Session) -> None:
    password = session.settings.read().get(PASSWORD_KEY)
    assert password
    assert not any(password in line for line in session.output)


@then(
    "slate з ключем і адресою зі файлу налаштувань отримує відповідь закритого Prowlarr"
)
def slate_still_works(
    session: Session, prowlarr: FakeProwlarrApi, config_path: Path
) -> None:
    assert session.error is None, session.error
    values = session.settings.read()
    assert values["SLATE_PROWLARR_URL"] == "http://127.0.0.1:9696"
    assert prowlarr.listening == "127.0.0.1"
    server = ProwlarrSetup(config_path, urlopen=prowlarr.urlopen).connect(
        values.get("SLATE_PROWLARR_URL", ""), values.get("SLATE_PROWLARR_API_KEY", "")
    )
    assert [offer.name for offer in server.public_indexers()] == ["YTS"]


@then(parsers.parse('у Prowlarr лишився вхід "{user}" з паролем "{password}"'))
def own_login_kept(prowlarr: FakeProwlarrApi, user: str, password: str) -> None:
    assert prowlarr.host_config["username"] == user
    assert prowlarr.host_config["password"] == password


@then("Prowlarr не отримував змін входу")
def no_login_changes(prowlarr: FakeProwlarrApi) -> None:
    assert prowlarr.login_changes == 0


@then("пароль у файлі налаштувань той самий")
def same_password(session: Session, remembered: list[str]) -> None:
    assert session.error is None, session.error
    assert remembered[0]
    assert session.settings.read().get(PASSWORD_KEY) == remembered[0]


@then("вхід у Prowlarr змінено один раз")
def login_changed_once(prowlarr: FakeProwlarrApi) -> None:
    assert prowlarr.login_changes == 1


@then(parsers.parse('ufw дозволяє порт {port:d} з "{source}"'))
def ufw_allows(ufw: FakeUfw, port: int, source: str) -> None:
    assert FirewallRule(source, port) in ufw.rules, ufw.rules


@then(parsers.parse("ufw не дозволяє порт {port:d}"))
def ufw_denies(ufw: FakeUfw, port: int) -> None:
    assert all(rule.port != port for rule in ufw.rules), ufw.rules


@then(parsers.parse("ufw має рівно 1 правило для порту {port:d}"))
def ufw_has_one(ufw: FakeUfw, port: int) -> None:
    assert [rule for rule in ufw.rules if rule.port == port] != []
    assert len([rule for rule in ufw.rules if rule.port == port]) == 1


@then(parsers.parse('майстер каже, що порт проксі Prowlarr не відкрито: "{reason}"'))
def proxy_not_opened(session: Session, reason: str) -> None:
    assert any(
        "порт проксі Prowlarr не відкрито" in line and reason in line
        for line in session.output
    ), session.output
