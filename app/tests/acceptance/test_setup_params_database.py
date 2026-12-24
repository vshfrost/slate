"""Кроки для features/setup_params_database.feature: майстер і справжня база."""

from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.settings.desk import SettingsDesk
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from bootstrap.setup_settings import DatabaseSettingsStore
from infrastructure.db.unit_of_work import unit_of_work_factory
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from tests.support.clock import FakeClock
from tests.support.setup import FakeNetwork, FakeUfw, Session

scenarios("features/setup_params_database.feature")


def _desk(engine: AsyncEngine, clock: FakeClock) -> SettingsDesk:
    return SettingsDesk(uow=unit_of_work_factory(engine), clock=clock)


@given("у файлі налаштувань адреса бази сценарію")
def env_with_database(session: Session, database_url: str) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(f"SLATE_DATABASE_URL={database_url}\n")
    session.env_path.chmod(0o600)


@given(parsers.parse("в кабінеті ліміт скачувань {gb:d} ГБ"))
def cabinet_limit(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, gb: int
) -> None:
    portal.call(_desk(engine, clock).change, {"download_limit_gb": gb})


@when('запускають крок "params" з базою')
def run_params(session: Session) -> None:
    steps = build_steps(FakeNetwork([]), LocalFolders(), UfwFirewall(FakeUfw()))
    database = DatabaseSettingsStore(session.settings.read)
    try:
        Setup(steps, session.prompter(), session.settings, database).run("params")
    except SetupError as error:
        session.error = error


@then(parsers.parse('в базі зона "{zone}"'))
def stored_zone(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, zone: str
) -> None:
    assert portal.call(_desk(engine, clock).current).timezone == zone


@then(parsers.parse("в базі ліміт скачувань {gb:d} ГБ"))
def stored_limit(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, gb: int
) -> None:
    assert portal.call(_desk(engine, clock).current).download_limit_gb == gb


@then(parsers.parse("в базі Dolby Vision телевізора {state}"))
def stored_tv_dv(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, state: str
) -> None:
    current = portal.call(_desk(engine, clock).current)
    assert current.tv_dolby_vision == (state == "увімкнено")


@then(parsers.parse("в базі найбільший бітрейт телевізора {mbps:d} Мбіт/с"))
def stored_tv_mbps(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, mbps: int
) -> None:
    assert portal.call(_desk(engine, clock).current).tv_max_mbps == mbps


@then(parsers.parse("в базі перетворення Dolby Vision {state}"))
def stored_dv(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, state: str
) -> None:
    current = portal.call(_desk(engine, clock).current)
    assert current.remux_dv == (state == "увімкнено")
