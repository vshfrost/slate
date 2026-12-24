"""Кроки для features/settings_db.feature: налаштування в базі, перенесення зі slate.env, розклад."""

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.settings.desk import SettingsDesk
from application.settings.schedule import ConfiguredScheduler
from bootstrap.settings import Settings
from bootstrap.settings_seed import env_seed
from domain.shared.errors import InvalidValue
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock

scenarios("features/settings_db.feature")

ZONES = {"Києвом": "Europe/Kyiv", "UTC": "UTC"}


class Outcome:
    def __init__(self) -> None:
        self.env: dict[str, object] = {}
        self.refusal: InvalidValue | None = None


@pytest.fixture
def outcome() -> Outcome:
    return Outcome()


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def desk(uow: UnitOfWorkFactory, clock: FakeClock) -> SettingsDesk:
    return SettingsDesk(uow=uow, clock=clock)


def _env_settings(values: dict[str, object]) -> Settings:
    return Settings.model_validate(
        {
            "database_url": "postgresql+psycopg://unused",
            **values,
        }
    )


@given(
    parsers.parse(
        'у slate.env: час перевірки серіалів "{times}", зона "{zone}", перетворення Dolby Vision {dv}'
    )
)
@when(
    parsers.parse(
        'у slate.env: час перевірки серіалів "{times}", зона "{zone}", перетворення Dolby Vision {dv}'
    )
)
def env_values(outcome: Outcome, times: str, zone: str, dv: str) -> None:
    outcome.env = {
        "series_check_times": times,
        "timezone": zone,
        "remux_dv_convert": dv == "увімкнено",
    }


@given(
    parsers.parse(
        "у slate.env: ліміт скачувань {gb:d} ГБ, Dolby Vision телевізора {dv}, найбільший бітрейт {mbps:d} Мбіт/с"
    )
)
def env_profile(outcome: Outcome, gb: int, dv: str, mbps: int) -> None:
    outcome.env = {
        "download_limit_gb": gb,
        "tv_dolby_vision": dv == "увімкнено",
        "tv_max_mbps": mbps,
    }


@given("у slate.env нічого не задано")
def env_empty(outcome: Outcome) -> None:
    outcome.env = {}


@given("slate запускається після оновлення")
@when("slate запускається після оновлення")
def start(portal: BlockingPortal, desk: SettingsDesk, outcome: Outcome) -> None:
    portal.call(desk.import_env, env_seed(_env_settings(outcome.env)))


@then(parsers.parse('в базі час перевірки серіалів "{times}"'))
def stored_series(portal: BlockingPortal, desk: SettingsDesk, times: str) -> None:
    current = portal.call(desk.current)
    assert ",".join(f"{at:%H:%M}" for at in current.series_times) == times


@then(parsers.parse('в базі час перевірки листа "{times}"'))
def stored_wait(portal: BlockingPortal, desk: SettingsDesk, times: str) -> None:
    current = portal.call(desk.current)
    assert ",".join(f"{at:%H:%M}" for at in current.wait_times) == times


@then(parsers.parse('в базі зона "{zone}"'))
def stored_zone(portal: BlockingPortal, desk: SettingsDesk, zone: str) -> None:
    assert portal.call(desk.current).timezone == zone


@then(parsers.parse("в базі перетворення Dolby Vision {state}"))
def stored_dv(portal: BlockingPortal, desk: SettingsDesk, state: str) -> None:
    assert portal.call(desk.current).remux_dv == (state == "увімкнено")


@then(parsers.parse("в базі авторемукс {state}"))
def stored_remux(portal: BlockingPortal, desk: SettingsDesk, state: str) -> None:
    assert portal.call(desk.current).remux == (state == "увімкнено")


@then(parsers.parse("в базі ліміт скачувань {gb:d} ГБ"))
def stored_limit(portal: BlockingPortal, desk: SettingsDesk, gb: int) -> None:
    assert portal.call(desk.current).download_limit_gb == gb


@then(parsers.parse("в базі Dolby Vision телевізора {state}"))
def stored_tv_dv(portal: BlockingPortal, desk: SettingsDesk, state: str) -> None:
    assert portal.call(desk.current).tv_dolby_vision == (state == "увімкнено")


@then(parsers.parse("в базі найбільший бітрейт телевізора {mbps:d} Мбіт/с"))
def stored_tv_mbps(portal: BlockingPortal, desk: SettingsDesk, mbps: int) -> None:
    assert portal.call(desk.current).tv_max_mbps == mbps


@then("в базі вимкнених трекерів нема")
def stored_no_trackers(portal: BlockingPortal, desk: SettingsDesk) -> None:
    assert portal.call(desk.current).disabled_trackers == frozenset()


@then("slate.env не має налаштувань мов, якості й екранок")
def not_in_env() -> None:
    names = " ".join(Settings.model_fields)
    for word in ("language", "quality", "screener"):
        assert word not in names


@then("зі slate.env у базу нічого з цього не переноситься")
def not_seeded(outcome: Outcome) -> None:
    seeded = env_seed(_env_settings(outcome.env))
    assert {"languages", "min_quality", "screeners"}.isdisjoint(seeded)


@then(parsers.parse('в базі мови "{codes}"'))
def stored_languages(portal: BlockingPortal, desk: SettingsDesk, codes: str) -> None:
    assert " ".join(portal.call(desk.current).languages) == codes


@then(parsers.parse("в базі найнижча якість {quality}"))
def stored_quality(portal: BlockingPortal, desk: SettingsDesk, quality: str) -> None:
    assert portal.call(desk.current).min_quality == json.loads(quality)


@then(parsers.parse("в базі екранки {state}"))
def stored_screeners(portal: BlockingPortal, desk: SettingsDesk, state: str) -> None:
    assert portal.call(desk.current).screeners == (state == "увімкнено")


@when(
    parsers.parse(
        'людина одним запитом змінює мови на {languages} і якість на "{quality}"'
    )
)
def change_languages_and_quality(
    portal: BlockingPortal,
    desk: SettingsDesk,
    outcome: Outcome,
    languages: str,
    quality: str,
) -> None:
    async def run() -> None:
        try:
            await desk.change(
                {"languages": json.loads(languages), "min_quality": quality}
            )
        except InvalidValue as refusal:
            outcome.refusal = refusal

    portal.call(run)


@given(parsers.parse('людина змінює "{key}" на "{value}"'))
def change(portal: BlockingPortal, desk: SettingsDesk, key: str, value: str) -> None:
    portal.call(desk.change, {key: value})


@given(parsers.parse('людина ставить "{key}" у {value}'))
@when(parsers.parse('людина ставить "{key}" у {value}'))
def put_json(portal: BlockingPortal, desk: SettingsDesk, key: str, value: str) -> None:
    async def run() -> None:
        try:
            await desk.change({key: json.loads(value)})
        except InvalidValue as refusal:
            raise AssertionError(f"значення не прийнято: {refusal.message}") from None

    portal.call(run)


@when(parsers.parse("людина змінює {key} на {value}"))
def change_refused(
    portal: BlockingPortal,
    desk: SettingsDesk,
    outcome: Outcome,
    key: str,
    value: str,
) -> None:
    async def run() -> None:
        try:
            await desk.change({json.loads(key): json.loads(value)})
        except InvalidValue as refusal:
            outcome.refusal = refusal

    portal.call(run)


@when(
    parsers.parse(
        'людина одним запитом змінює "{first}" на "{first_value}" і "{second}" на "{second_value}"'
    )
)
def change_together(
    portal: BlockingPortal,
    desk: SettingsDesk,
    outcome: Outcome,
    first: str,
    first_value: str,
    second: str,
    second_value: str,
) -> None:
    async def run() -> None:
        try:
            await desk.change({first: first_value, second: second_value})
        except InvalidValue as refusal:
            outcome.refusal = refusal

    portal.call(run)


@then(parsers.parse('відмова з поясненням "{fragment}"'))
def refused(outcome: Outcome, fragment: str) -> None:
    assert outcome.refusal is not None, "відмови не було"
    assert fragment in outcome.refusal.message


def _at(moment: str, zone: str) -> datetime:
    return datetime.strptime(moment, "%Y-%m-%d %H:%M").replace(
        tzinfo=ZoneInfo(ZONES[zone])
    )


@given(
    parsers.re(r"зараз (?P<moment>\d{4}-\d\d-\d\d \d\d:\d\d) за (?P<zone>Києвом|UTC)")
)
def now_is(clock: FakeClock, moment: str, zone: str) -> None:
    clock.advance(_at(moment, zone) - clock.now())


def _tick(
    portal: BlockingPortal,
    desk: SettingsDesk,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> None:
    scheduler = ConfiguredScheduler(
        settings=desk, queue=queue, clock=clock, grace=timedelta(minutes=10)
    )
    portal.call(scheduler.tick)


@given("воркер ставить задачі за розкладом")
def tick_given(
    portal: BlockingPortal,
    desk: SettingsDesk,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> None:
    _tick(portal, desk, queue, clock)


@when(
    parsers.re(
        r"настає (?P<moment>\d{4}-\d\d-\d\d \d\d:\d\d) за (?P<zone>Києвом|UTC) і воркер ставить задачі за розкладом"
    )
)
def tick_at(
    portal: BlockingPortal,
    desk: SettingsDesk,
    queue: PostgresJobQueue,
    clock: FakeClock,
    moment: str,
    zone: str,
) -> None:
    clock.advance(_at(moment, zone) - clock.now())
    _tick(portal, desk, queue, clock)


@when(
    parsers.re(
        r'настає (?P<moment>\d{4}-\d\d-\d\d \d\d:\d\d) за Києвом і людина змінює "(?P<key>\w+)" на "(?P<value>[^"]+)"'
    )
)
def change_at(
    portal: BlockingPortal,
    desk: SettingsDesk,
    clock: FakeClock,
    moment: str,
    key: str,
    value: str,
) -> None:
    clock.advance(_at(moment, "Києвом") - clock.now())
    portal.call(desk.change, {key: value})


def _count(portal: BlockingPortal, engine: AsyncEngine, kind: str) -> int:
    async def read() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE kind = :kind")
            return int((await conn.execute(query, {"kind": kind})).scalar_one())

    return portal.call(read)


@then(parsers.re(r"в черзі (?P<count>\d+) задач\w? перевірки листа"))
def wait_jobs(portal: BlockingPortal, engine: AsyncEngine, count: str) -> None:
    assert _count(portal, engine, "wait_scan") == int(count)


@then(parsers.re(r"в черзі (?P<count>\d+) задач\w? перевірки серій"))
def series_jobs(portal: BlockingPortal, engine: AsyncEngine, count: str) -> None:
    assert _count(portal, engine, "series_scan") == int(count)
