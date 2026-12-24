"""Кроки для features/waits.feature: паузи з оточення доходять до use case-ів зібраного застосунку."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import SecretStr, ValidationError
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.broadcast import DELIVER_JOB
from application.download.watch import READY_JOB, ready_payload
from application.ports.searches import SearchRecord, SearchRow
from application.ports.torrent_files import TorrentFileRecord
from bootstrap.container import Container, build_container
from bootstrap.settings import Settings
from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog
from tests.support.torrents import FakeDownloads, FakeProbe, FakeStreamer

scenarios("features/waits.feature")

GB = 1024**3
USER = UserId(UUID(int=1))


@dataclass
class Startup:
    refusal: ValidationError | None = None


@pytest.fixture
def startup() -> Startup:
    return Startup()


@pytest.fixture
def streamer(clock: FakeClock) -> FakeStreamer:
    return FakeStreamer(clock)


@pytest.fixture
def downloads() -> FakeDownloads:
    return FakeDownloads()


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def container(
    monkeypatch: pytest.MonkeyPatch,
    portal: BlockingPortal,
    database_url: str,
    clock: FakeClock,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    messenger: FakeMessenger,
) -> Iterator[Container]:
    """Застосунок, зібраний як у проді; підмінено лише годинник і зовнішні сервіси."""
    fakes = {
        "SystemClock": lambda: clock,
        "TorrServer": lambda **_: streamer,
        "QBittorrentDownloads": lambda **_: downloads,
        "Ffprobe": lambda **_: FakeProbe(),
        "Jellyfin": lambda **_: FakeMediaServer(),
        "build_catalog": lambda *_: FakeCatalog(),
        "build_messenger": lambda *_: messenger,
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(f"bootstrap.container.{name}", fake)
    built = build_container(
        Settings(
            environment="test",
            database_url=SecretStr(database_url),
            chat_channel="telegram",
            telegram_bot_token=SecretStr("123456:bot-token-for-bdd"),
            telegram_chat_id="-1001234567890",
        )
    )
    yield built
    portal.call(built.engine.dispose)


async def _register(container: Container) -> None:
    async with container.unit_of_work() as tx:
        await tx.users.add(
            User(id=USER, chat_user_id=ChatUserId("1002"), role=Role.USER), name="Влад"
        )
        await tx.commit()


@given(parsers.parse('SLATE_{name}="{value}"'))
def variable(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(f"SLATE_{name}", value)


@given("паузи в налаштуваннях не задані")
def defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DOWNLOAD_CHECK", "DELIVERY_RETRY_BASE", "SPEED_MEASURE"):
        monkeypatch.delenv(f"SLATE_{name}_SECONDS", raising=False)


@given("чат мовчить")
def chat_silent(messenger: FakeMessenger) -> None:
    messenger.unavailable = True


@when("людина ставить роздачу на скачування")
def download_release(
    portal: BlockingPortal,
    container: Container,
    clock: FakeClock,
    downloads: FakeDownloads,
) -> None:
    row = SearchRow(
        title="Дюна 2021 1080p WEB-DL Ukr",
        link="dune",
        indexer="Toloka",
        size=20 * GB,
        seeders=100,
        res="1080p",
        source="WEB-DL",
        hdr="",
        ua=True,
        advice="",
    )
    record = SearchRecord(
        id=UUID(int=2),
        query="Дюна",
        created_at=clock.now(),
        message_id="m1",
        rows=(row,),
    )

    async def add() -> None:
        await _register(container)
        async with container.unit_of_work() as tx:
            await tx.searches.save(record)
            await tx.commit()
        await container.download_release.execute(
            {
                "search_id": record.id.hex,
                "number": 1,
                "message_id": "m2",
                "view_id": UUID(int=3).hex,
                "user_id": str(USER),
            }
        )

    portal.call(add)
    assert len(downloads.added) == 1


@when("воркер перевіряє скачування, що ще качається")
def check_unfinished(
    portal: BlockingPortal, container: Container, downloads: FakeDownloads
) -> None:
    downloads.put("abc", progress=0.5)
    _, payload = ready_payload("abc", "view", "Дюна")
    portal.call(container.watch_download.execute, payload)


@when("воркер бачить, що скачування готове")
def check_finished(
    portal: BlockingPortal, container: Container, downloads: FakeDownloads
) -> None:
    downloads.put("abc", progress=1.0)
    _, payload = ready_payload("abc", "view", "Дюна")
    portal.call(container.watch_download.execute, payload)


@when("повтор доставки знову не доходить")
def retry_fails(
    portal: BlockingPortal,
    container: Container,
    engine: AsyncEngine,
    clock: FakeClock,
) -> None:
    deliveries = PostgresJobQueue(engine, clock, only=(DELIVER_JOB,))

    async def run() -> None:
        job = await deliveries.claim("test")
        assert job is not None
        assert container.delivery is not None
        await container.delivery.execute(job.payload)
        await deliveries.complete(job.id, attempt=job.attempts)

    portal.call(run)


@when("slate перевіряє файл роздачі")
def check_file(portal: BlockingPortal, container: Container) -> None:
    row = SearchRow(
        title="Дюна 2021 1080p WEB-DL Ukr",
        link="dune",
        indexer="Toloka",
        size=20 * GB,
        seeders=100,
        res="1080p",
        source="WEB-DL",
        hdr="",
        ua=True,
        advice="",
    )
    portal.call(container.search_check.check_file.execute, row)


@when("slate міряє файл .torrent")
def measure_torrent_file(
    portal: BlockingPortal, container: Container, clock: FakeClock
) -> None:
    record = TorrentFileRecord(
        id=UUID(int=4),
        user_id=USER,
        created_at=clock.now(),
        name="Дюна",
        info_hash="a" * 40,
        files=(),
        size=20 * GB,
        content=b"d4:infodee",
    )

    async def measure() -> None:
        await _register(container)
        async with container.unit_of_work() as tx:
            await tx.torrent_files.save(record)
            await tx.commit()
        await container.measure_torrent_file.execute({"id": record.id.hex})

    portal.call(measure)


@when("slate читає налаштування на старті")
def read_settings(startup: Startup) -> None:
    try:
        Settings(database_url=SecretStr("postgresql+psycopg://unused"))
    except ValidationError as error:
        startup.refusal = error


def _waits(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, kind: str
) -> list[timedelta]:
    """Через скільки виконаються задачі виду, що чекають у черзі."""

    async def queued() -> list[timedelta]:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text(
                    "SELECT run_at FROM jobs WHERE kind = :kind AND state = 'queued'"
                    " ORDER BY run_at"
                ),
                {"kind": kind},
            )
            return [row.run_at - clock.now() for row in rows]

    return portal.call(queued)


@then(parsers.parse("перевірка скачування запланована через {seconds:d} с"))
def next_check(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, seconds: int
) -> None:
    assert _waits(portal, engine, clock, READY_JOB) == [timedelta(seconds=seconds)]


@then(parsers.parse("повтор доставки в чат запланований через {seconds:d} с"))
def next_delivery(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, seconds: int
) -> None:
    assert _waits(portal, engine, clock, DELIVER_JOB) == [timedelta(seconds=seconds)]


@then(parsers.parse('TorrServer міряв швидкість відрізками "{slices}" с'))
def measured_for(streamer: FakeStreamer, slices: str) -> None:
    assert streamer.speed_waits == [float(part) for part in slices.split(", ")]


@then(parsers.parse("старт відхилено: SLATE_{name} має бути більшою за нуль"))
def refused(startup: Startup, name: str) -> None:
    assert startup.refusal is not None
    assert [(e["loc"], e["type"]) for e in startup.refusal.errors()] == [
        ((name.lower(),), "greater_than")
    ]
