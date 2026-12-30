"""Кроки для features/remux_*.feature: справжні файли й черга, підроблені ffmpeg і dovi_tool."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.download.watch import WatchDownload, ready_payload
from application.jobs.processor import JobHandler, JobProcessor
from application.now.show import NowList
from application.ports.remux import Remux
from application.ports.viewing import View
from application.remux.run import REMUX_JOB, AutoRemux
from application.settings.desk import SettingsDesk
from domain.identity.ids import UserId
from domain.jobs.retry import RetryPolicy
from domain.releases.remux import RemuxState
from domain.settings.values import REMUX, REMUX_DV
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.lane import ExclusiveLane
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.remux.ffmpeg import FfmpegFiles
from tests.support.clock import FakeClock
from tests.support.jobs import snapshots
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.now_view import plain
from tests.support.remux import ContentProbe, Tools
from tests.support.torrents import FakeDownloads, FakeStreamer

scenarios(
    "features/remux_run.feature",
    "features/remux_lock.feature",
    "features/remux_dv.feature",
    "features/remux_switch.feature",
    "features/remux_journal.feature",
)

GB = 1024**3


class World:
    def __init__(self, root: Path, downloads: FakeDownloads) -> None:
        self.disk = root / "downloads"
        self.disk.mkdir()
        (root / "tools").mkdir()
        self.tools = Tools(root / "tools")
        self.downloads = downloads
        self.probe = ContentProbe()
        self.media_server = FakeMediaServer()
        self.messenger = FakeMessenger()
        self.dovi = "dovi_tool"
        self.free = 500 * GB
        self.films: dict[str, Path] = {}
        self.seen: list[str] = []
        self.running: Future[bool] | None = None

    def add(self, name: str, filename: str) -> None:
        folder = self.disk / name
        folder.mkdir()
        (folder / filename).write_bytes(b"original")
        self.films[name] = folder / filename
        self.downloads.put(
            name,
            name=name,
            progress=1.0,
            size=20 * GB,
            content_path=f"/downloads/{name}",
        )


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path, FakeDownloads())


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


class _Files(FfmpegFiles):
    """Вільне місце задає сценарій, а не диск машини."""

    world: World

    async def free_space(self, path: str) -> int:
        return self.world.free


def _remux(
    world: World, uow: UnitOfWorkFactory, queue: PostgresJobQueue, clock: FakeClock
) -> AutoRemux:
    files = _Files(
        downloads_dir=str(world.disk),
        save_path="/downloads",
        ffmpeg=world.tools.path("ffmpeg"),
        dovi_tool=world.tools.path(world.dovi),
    )
    files.world = world
    return AutoRemux(
        remuxes=uow,
        downloads=world.downloads,
        files=files,
        probe=world.probe,
        media_server=world.media_server,
        messenger=world.messenger,
        queue=queue,
        clock=clock,
        settings=SettingsDesk(uow=uow, clock=clock),
    )


def _listing(
    world: World, uow: UnitOfWorkFactory, queue: PostgresJobQueue, clock: FakeClock
) -> NowList:
    return NowList(
        streamer=FakeStreamer(clock),
        downloads=world.downloads,
        messenger=world.messenger,
        queue=queue,
        clock=clock,
        remuxes=uow,
    )


def _processor(
    queue: PostgresJobQueue,
    clock: FakeClock,
    handlers: dict[str, JobHandler],
    *,
    abandoned_after: int,
) -> JobProcessor:
    retry = RetryPolicy(
        max_attempts=5,
        base_delay=timedelta(seconds=30),
        max_delay=timedelta(hours=1),
        abandoned_after=timedelta(seconds=abandoned_after),
    )
    return JobProcessor(
        queue=queue, handlers=handlers, retry=retry, clock=clock, worker_id="test"
    )


@pytest.fixture
def lane(
    world: World, uow: UnitOfWorkFactory, engine: AsyncEngine, clock: FakeClock
) -> Callable[[], ExclusiveLane]:
    """Новий воркер смуги ремуксу."""

    def build() -> ExclusiveLane:
        queue = PostgresJobQueue(engine, clock, only=(REMUX_JOB,))
        remux = _remux(world, uow, queue, clock)
        processor = _processor(
            queue, clock, {REMUX_JOB: remux.execute}, abandoned_after=0
        )
        return ExclusiveLane(engine, processor)

    return build


def _request(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    name: str,
) -> None:
    portal.call(_remux(world, uow, queue, clock).request, name, f"v-{name}", name)


@given(parsers.parse('скачано фільм "{name}" з файлом "{filename}"'))
def film(world: World, name: str, filename: str) -> None:
    world.add(name, filename)


@given("у файлу погане переплетення")
def bad_interleave(world: World) -> None:
    world.probe.interleave_gap = 300 * 1024**2


@given("у файлу moov у кінці")
def moov(world: World) -> None:
    world.probe.moov_at_end = True


@given("у файлу Dolby Vision профілю 7")
def profile7(world: World) -> None:
    world.probe.dv_profile = 7


@given("переведення Dolby Vision увімкнено")
def dv_on(portal: BlockingPortal, uow: UnitOfWorkFactory, clock: FakeClock) -> None:
    portal.call(SettingsDesk(uow=uow, clock=clock).change, {REMUX_DV: True})


@given("авторемукс вимкнено")
def remux_off(portal: BlockingPortal, uow: UnitOfWorkFactory, clock: FakeClock) -> None:
    portal.call(SettingsDesk(uow=uow, clock=clock).change, {REMUX: False})


@given(parsers.parse('скачування "{name}" почалось з увімкненим авторемуксом'))
def download_started(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    name: str,
) -> None:
    portal.call(_remux(world, uow, queue, clock).expect, name)


@when(parsers.parse('скачування "{name}" докачалось'))
def download_finished(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    name: str,
) -> None:
    _request(portal, world, uow, queue, clock, name)


@then("задач ремуксу в черзі нема")
def no_remux_jobs(portal: BlockingPortal, engine: AsyncEngine) -> None:
    jobs = portal.call(snapshots, engine)
    assert [j for j in jobs if j.kind == REMUX_JOB] == []


@then("стану ремуксу в базі нема")
def no_remux_state(portal: BlockingPortal, uow: UnitOfWorkFactory) -> None:
    async def read() -> Remux | None:
        async with uow() as tx:
            return await tx.remuxes.get("Dune")

    assert portal.call(read) is None


@then("файл лишився оригінальним")
def original(world: World) -> None:
    assert world.films["Dune"].read_bytes() == b"original"


@given("dovi_tool не встановлено")
def no_dovi(world: World) -> None:
    world.dovi = "missing_dovi_tool"


@given(parsers.parse("{tool} падає"))
def tool_fails(world: World, tool: str) -> None:
    world.tools.fail(tool)


@given("ремукс не прибирає проблему")
def still_bad(world: World) -> None:
    world.probe.still_bad = True


@given("ремукс губить звук")
def lost_audio(world: World) -> None:
    world.probe.lost_audio = True


@given("ffprobe не читає файл")
def unreadable(world: World) -> None:
    world.probe.failing = True


@given(parsers.parse('файл "{filename}" дивляться в Jellyfin'))
def watching(world: World, filename: str) -> None:
    world.media_server.playing.add(filename)


@when("перегляд скінчився")
def stopped_watching(world: World) -> None:
    world.media_server.playing.clear()


@given("Jellyfin недоступний")
def jellyfin_down(world: World) -> None:
    world.media_server.down = True


def _when_remuxed(world: World, happen: Callable[[], object]) -> None:
    """`happen` — коли перевіряють уже готовий результат ffmpeg."""

    async def hook() -> None:
        if world.tools.calls("ffmpeg"):
            happen()

    world.probe.on_probe = hook


@given("перегляд почнеться, поки працює ffmpeg")
def starts_watching(world: World) -> None:
    _when_remuxed(world, lambda: world.media_server.playing.add("dune.mkv"))


@given("скачування приберуть, поки працює ffmpeg")
def removed_meanwhile(world: World) -> None:
    _when_remuxed(world, world.downloads.items.clear)


@given(parsers.parse("на диску вільно {free:d} ГБ"))
def free_space(world: World, free: int) -> None:
    world.free = free * GB


@given("поруч лежить ще один повноцінний відеофайл")
def second_video(world: World) -> None:
    (world.films["Dune"].parent / "other.mkv").write_bytes(b"original")


@given(parsers.parse('торент "{name}" вказує поза теку скачувань'))
def outside(world: World, name: str) -> None:
    world.downloads.put(name, name=name, progress=1.0, content_path="/etc")


@given("список дивляться під час кожного кроку")
def peeking(
    world: World, uow: UnitOfWorkFactory, queue: PostgresJobQueue, clock: FakeClock
) -> None:
    listing = _listing(world, uow, queue, clock)

    async def peek() -> None:
        await listing.show()
        world.seen.append(plain(world.messenger.sent.pop().text))

    world.probe.on_probe = peek


@given(parsers.parse('за скачуванням "{name}" стежать з авторемуксом'))
def watched(portal: BlockingPortal, queue: PostgresJobQueue, name: str) -> None:
    kind, payload = ready_payload(name, "v1", name)
    portal.call(queue.enqueue, kind, payload)


@given("воркер перевіряє готовність")
@when("воркер перевіряє готовність")
def check_ready(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> None:
    watch = WatchDownload(
        downloads=world.downloads,
        messenger=world.messenger,
        queue=queue,
        clock=clock,
        media_server=world.media_server,
        viewing=uow,
        remux=_remux(world, uow, queue, clock),
    )
    job = portal.call(queue.claim, "test")
    assert job is not None
    portal.call(watch.execute, job.payload)

    async def done() -> None:
        await queue.complete(job.id, attempt=job.attempts)

    portal.call(done)


@then("поставлено задачу аналізу")
def analysis_queued(portal: BlockingPortal, engine: AsyncEngine) -> None:
    jobs = portal.call(snapshots, engine)
    assert [j.state for j in jobs if j.kind == REMUX_JOB] == ["queued"]


@when("поставлено аналіз і воркер ремуксу бере задачу")
def request_and_run(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    lane: Callable[[], ExclusiveLane],
) -> None:
    _request(portal, world, uow, queue, clock, "Dune")
    assert portal.call(lane().run_next), "задачі ремуксу нема"


@when("воркер ремуксу бере задачу")
def run_lane(portal: BlockingPortal, lane: Callable[[], ExclusiveLane]) -> None:
    assert portal.call(lane().run_next), "задачі ремуксу нема"


@given("воркер уже тричі обривався на цьому файлі")
def interrupted(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> None:
    _request(portal, world, uow, queue, clock, "Dune")

    async def interrupt() -> None:
        async with uow() as tx:
            await tx.remuxes.save(
                Remux(info_hash="Dune", state=RemuxState.REMUXING, attempts=3)
            )
            await tx.commit()

    portal.call(interrupt)


@then("ffmpeg писав в інший файл поруч")
def wrote_aside(world: World) -> None:
    (call,) = world.tools.calls("ffmpeg")
    target = Path(call[-1].removeprefix("file:"))
    assert target != world.films["Dune"]
    assert target.parent == world.films["Dune"].parent
    assert target.suffix == ".mkv"


@then("ffmpeg не запускали")
def no_ffmpeg(world: World) -> None:
    assert world.probe.probed or world.messenger.sent, "задача нічого не зробила"
    assert world.tools.calls("ffmpeg") == []


@then("ffmpeg не викликали")
def ffmpeg_idle(world: World) -> None:
    assert world.tools.calls("ffmpeg") == []


@then(parsers.re(r"ffmpeg запускали (?P<count>\d+) раз[иів]*"))
def ffmpeg_count(world: World, count: str) -> None:
    assert len(world.tools.calls("ffmpeg")) == int(count)


@then("dovi_tool запускали")
def dovi_called(world: World) -> None:
    (call,) = world.tools.calls("dovi_tool")
    assert call[:4] == ["-m", "2", "convert", "--discard"]


@then("dovi_tool не запускали")
def dovi_not_called(world: World) -> None:
    assert world.probe.probed, "файл не аналізували"
    assert world.tools.calls("dovi_tool") == []


@then("файл замінено результатом")
def replaced(world: World) -> None:
    assert world.films["Dune"].read_bytes() == b"remuxed"


@then(parsers.parse('файл "{filename}" замінено результатом'))
def replaced_named(world: World, filename: str) -> None:
    assert world.running is not None
    assert world.running.result(timeout=30)
    assert world.films["Dune"].read_bytes() == b"remuxed"


@then("файл переведено в P8.1")
def converted(world: World) -> None:
    assert world.films["Dune"].read_bytes() == b"dv81"


@then("файл не змінено")
def untouched(world: World) -> None:
    assert world.probe.probed, "файл не аналізували"
    assert world.films["Dune"].read_bytes() == b"original"


@then("тимчасових файлів не лишилось")
def no_leftovers(world: World) -> None:
    film = world.films["Dune"]
    assert list(film.parent.iterdir()) == [film]


@then(parsers.parse('торент "{name}" зупинено'))
def torrent_stopped(world: World, name: str) -> None:
    assert world.downloads.stopped == [name]


@then("торент не зупиняли")
def torrent_running(world: World) -> None:
    assert world.probe.probed, "файл не аналізували"
    assert world.downloads.stopped == []


@then(parsers.parse("Jellyfin перечитав бібліотеки {count:d} раз"))
def refreshed(world: World, count: int) -> None:
    assert world.media_server.refreshes == count


@then(parsers.parse('надіслано "{title}" з текстом "{body}"'))
def told(world: World, title: str, body: str) -> None:
    expected = [(title, body.replace("\\n", "\n"))]
    assert [(m.title, m.text) for m in world.messenger.sent] == expected


@then(parsers.parse('повідомлення "{title}" каже "{fragment}"'))
def says(world: World, title: str, fragment: str) -> None:
    assert [m.title for m in world.messenger.sent] == [title]
    assert fragment in world.messenger.sent[0].text


@then("повідомлень нема")
def silent(world: World) -> None:
    assert world.probe.probed, "файл не аналізували"
    assert world.messenger.sent == []


@then(parsers.parse("повідомлень рівно {count:d}"))
def message_count(world: World, count: int) -> None:
    assert len(world.messenger.sent) == count


def _list_text(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> str:
    portal.call(_listing(world, uow, queue, clock).show)
    return plain(world.messenger.sent.pop().text)


@then(parsers.parse('у списку "{fragment}"'))
def list_has(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    fragment: str,
) -> None:
    assert fragment in _list_text(portal, world, uow, queue, clock)


@then(parsers.parse('під час кроків список показував "{first}", потім "{second}"'))
def steps_shown(world: World, first: str, second: str) -> None:
    assert first in world.seen[0]
    assert second in world.seen[-1]


@given("поставлено аналіз обох")
def request_both(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> None:
    for name in ("Dune", "Arrival"):
        _request(portal, world, uow, queue, clock, name)
        clock.advance(timedelta(seconds=1))


@given(parsers.parse('поставлено аналіз "{name}"'))
def request_one(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    name: str,
) -> None:
    _request(portal, world, uow, queue, clock, name)


@given("в черзі є інша задача")
def other_job(portal: BlockingPortal, queue: PostgresJobQueue) -> None:
    portal.call(queue.enqueue, "other", {})


@when("перший воркер ремуксу застряг у ffmpeg")
def first_stuck(
    portal: BlockingPortal, world: World, lane: Callable[[], ExclusiveLane]
) -> None:
    world.tools.hold()
    world.running = portal.start_task_soon(lane().run_next)

    async def started() -> None:
        for _ in range(250):
            if world.tools.calls("ffmpeg"):
                return
            await asyncio.sleep(0.02)

    portal.call(started)
    assert world.tools.calls("ffmpeg"), "ffmpeg не стартував"


@then("другий воркер ремуксу задачу не бере")
def second_waits(portal: BlockingPortal, lane: Callable[[], ExclusiveLane]) -> None:
    assert portal.call(lane().run_next) is False


@when("ffmpeg відпускають")
def let_go(world: World) -> None:
    world.tools.release()


@then("другий воркер ремуксу бере задачу")
def second_runs(
    portal: BlockingPortal, world: World, lane: Callable[[], ExclusiveLane]
) -> None:
    if world.running is not None:
        assert world.running.result(timeout=30)
    assert portal.call(lane().run_next)


@then("основний воркер виконує лише іншу задачу")
def main_worker(portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock) -> None:
    async def other(payload: object) -> None:
        return None

    queue = PostgresJobQueue(engine, clock, skip=(REMUX_JOB,))
    processor = _processor(queue, clock, {"other": other}, abandoned_after=900)
    assert portal.call(processor.run_next)
    assert not portal.call(processor.run_next)
    jobs = portal.call(snapshots, engine)
    assert {j.kind: j.state for j in jobs} == {
        "other": "succeeded",
        REMUX_JOB: "running",
    }


@given("задачу ремуксу взяв воркер і впав")
def crashed(portal: BlockingPortal, queue: PostgresJobQueue) -> None:
    job = portal.call(queue.claim, "dead")
    assert job is not None


@when("перевірка готовності повторюється")
def requested_again(
    portal: BlockingPortal,
    world: World,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> None:
    _request(portal, world, uow, queue, clock, "Dune")


AUTHOR = "00000000-0000-0000-0000-000000000042"


@given(parsers.parse('за скачуванням "{name}" з автором стежать з авторемуксом'))
def watched_with_author(
    portal: BlockingPortal, queue: PostgresJobQueue, name: str
) -> None:
    kind, payload = ready_payload(name, "v1", name)
    portal.call(queue.enqueue, kind, {**payload, "user_id": AUTHOR})


@then(parsers.parse("задачі ремуксу несуть цього автора, їх {count:d}"))
def remux_authors(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    async def read() -> list[str | None]:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT payload ->> 'user_id' FROM jobs WHERE kind = :kind"),
                {"kind": REMUX_JOB},
            )
            return [author for (author,) in rows]

    assert portal.call(read) == [AUTHOR] * count


# --- Журнал зберігає результат авторемуксу (features/remux_journal) ---

RESULTS = {
    "зроблено": "done",
    "не потрібен": "clean",
    "пропущено": "skipped",
    "помилка": "failed",
}


@given(parsers.parse('у журналі є скачування "{name}"'))
def journal_download(portal: BlockingPortal, uow: UnitOfWorkFactory, name: str) -> None:
    async def add() -> None:
        async with uow() as tx:
            await tx.viewing.add_view(
                View(
                    id=UUID(int=1),
                    user_id=UserId(UUID(int=2)),
                    title=name,
                    quality="4K",
                    tracker="Toloka",
                    info_hash=name,
                    watched_at=datetime(2026, 1, 1, tzinfo=UTC),
                    downloaded=True,
                    size=20 * GB,
                )
            )
            await tx.commit()

    portal.call(add)


def _journal_entry(portal: BlockingPortal, engine: AsyncEngine) -> dict[str, Any]:
    async def read() -> dict[str, Any]:
        async with engine.connect() as conn:
            rows = await conn.execute(text("SELECT to_jsonb(v) FROM views v"))
            ((entry,),) = rows.all()
            return dict(entry)

    return portal.call(read)


@then(parsers.parse('у журналі результат ремуксу "{result}"'))
def journal_remux(portal: BlockingPortal, engine: AsyncEngine, result: str) -> None:
    entry = _journal_entry(portal, engine)
    assert "remux_result" in entry
    assert entry["remux_result"] == RESULTS[result]


@then("у журналі результат ремуксу невідомий")
def journal_remux_unknown(portal: BlockingPortal, engine: AsyncEngine) -> None:
    entry = _journal_entry(portal, engine)
    assert "remux_result" in entry
    assert entry["remux_result"] is None
