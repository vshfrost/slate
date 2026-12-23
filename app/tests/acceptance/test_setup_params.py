"""Кроки для features/setup_params.feature."""

from pytest_bdd import given, parsers, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from tests.support.setup import FakeNetwork, FakeUfw, Session

scenarios("features/setup_params.feature")


@when('запускають крок "params"')
def run_params(session: Session) -> None:
    steps = build_steps(FakeNetwork([]), LocalFolders(), UfwFirewall(FakeUfw()))
    try:
        Setup(steps, session.prompter(), session.settings, session.database).run(
            "params"
        )
    except SetupError as error:
        session.error = error


@then(parsers.parse('у файлі налаштувань є "{text}"'))
def env_contains(session: Session, text: str) -> None:
    assert text in session.env_path.read_text().splitlines()


@given(parsers.parse('у базі налаштувань "{key}" значення "{value}"'))
def database_has(session: Session, key: str, value: str) -> None:
    session.database.values[key] = value


@then(parsers.re(r"майстер питав: (?P<keys>.+)$"))
def asked_exactly(session: Session, keys: str) -> None:
    assert session.asked == [key.strip().strip('"') for key in keys.split(",")]
