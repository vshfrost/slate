"""Кроки для features/board_search*.feature: пошук з борди через HTTP, воркер — задачі з черги."""

import asyncio
import json
import logging
import re
import socket
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import UUID

import pytest
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from starlette.testclient import TestClient

from application.ports.media import TitleMatch, WorkDetails
from application.ports.searches import SearchRecord, SearchRow
from application.ports.viewing import View
from application.search import replies
from application.search.check import SEARCH_CHECK_JOB, SEARCH_DELIVER_JOB, FileCheck
from application.search.selection import Selection
from application.search.start import SEARCH_JOB
from bootstrap.api import container_of, create_app
from bootstrap.container import Container
from bootstrap.settings import Settings
from bootstrap.worker import job_handlers
from domain.identity.channel import Channel
from domain.releases.file_check import Verdict
from domain.releases.library import TorrentFile
from domain.search.releases import FoundRelease
from domain.works.work import Work
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog, FakeIndex
from tests.support.search_rows import checked
from tests.support.torrents import (
    FakeDownloads,
    FakeProbe,
    FakeStreamer,
    info_hash_of,
)

scenarios(
    "features/board_search.feature",
    "features/board_search_actions.feature",
    "features/board_search_early.feature",
    "features/board_search_episodes.feature",
    "features/board_search_facts.feature",
    "features/board_search_facts_guards.feature",
    "features/board_search_language_hidden.feature",
    "features/board_search_language_queue.feature",
    "features/board_search_long_check.feature",
    "features/board_search_read_files.feature",
    "features/board_search_recommendation.feature",
    "features/board_search_language_state.feature",
    "features/board_search_page.feature",
    "features/board_search_replace.feature",
    "features/board_search_space.feature",
    "features/board_search_speed.feature",
    "features/board_search_speed_stale.feature",
    "features/board_search_title.feature",
    "features/board_search_title_first.feature",
    "features/board_search_title_reuse.feature",
    "features/board_search_title_series.feature",
    "features/board_search_title_text.feature",
    "features/board_search_versions.feature",
)

GB = 1024**3
SEARCH_KINDS = (SEARCH_JOB, SEARCH_CHECK_JOB, SEARCH_DELIVER_JOB)
BOARD_PATH = "/board/searches"


@dataclass
class World:
    client: TestClient
    container: Container
    clock: FakeClock
    index: FakeIndex
    catalog: FakeCatalog
    streamer: FakeStreamer
    probe: FakeProbe
    channel: FakeMessenger
    ids: dict[str, str] = field(default_factory=dict)  # запит → id пошуку
    response: Any = None
    views: list[Any] = field(default_factory=list)
    chat_id: UUID | None = None  # пошук, запущений з чату
    checks: list[FileCheck] = field(default_factory=list)  # останні читання файлів
    pressed_at: datetime | None = None  # коли людина просила довшу перевірку

    def queue(self, *kinds: str) -> PostgresJobQueue:
        return PostgresJobQueue(self.container.engine, self.clock, only=kinds)

    def run_jobs(self, kinds: tuple[str, ...], limit: int | None = None) -> None:
        """Бере задачі з черги й виконує їх, як воркер; `limit` — не більше стількох."""
        handlers = job_handlers(self.container)

        async def work() -> None:
            queue = self.queue(*kinds)
            done = 0
            while limit is None or done < limit:
                job = await queue.claim("test")
                if job is None:
                    return
                await handlers[job.kind](job.payload)
                await queue.complete(job.id, attempt=job.attempts)
                done += 1

        self.client.portal.call(work)  # type: ignore[union-attr]

    def run_everything(self) -> None:
        """Пошук, перевірки й надсилання результату — доки є що виконувати."""
        for _ in range(3):
            self.run_jobs(SEARCH_KINDS)

    def get(self, query: str) -> dict[str, Any]:
        assert query in self.ids, f"пошук «{query}» не запущено"
        response = self.client.get(f"{BOARD_PATH}/{self.ids[query]}")
        assert response.status_code == 200, response.text
        self.response = response
        body: dict[str, Any] = response.json()
        return body

    def rows(self, body: dict[str, Any]) -> dict[int, dict[str, Any]]:
        """Усі рядки пошуку за номером: групи й «найкраще для скачування»."""
        found: dict[int, dict[str, Any]] = {}
        for group in body["groups"]:
            for row in group["rows"]:
                found[row["n"]] = row
        if body["best_download"] is not None:
            found[body["best_download"]["n"]] = body["best_download"]
        return found

    def row(self, query: str, quality: str, source: str) -> dict[str, Any]:
        matches = [
            row
            for row in self.rows(self.get(query)).values()
            if row["quality"] == quality and row["source"] == source
        ]
        assert len(matches) == 1, f"{quality} {source}: знайдено {len(matches)}"
        return matches[0]


@pytest.fixture
def index() -> FakeIndex:
    return FakeIndex()


@pytest.fixture
def catalog() -> FakeCatalog:
    return FakeCatalog()


@pytest.fixture
def probe() -> FakeProbe:
    return FakeProbe()


@pytest.fixture
def downloads() -> FakeDownloads:
    return FakeDownloads()


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    clock: FakeClock,
    index: FakeIndex,
    catalog: FakeCatalog,
    probe: FakeProbe,
    downloads: FakeDownloads,
) -> Iterator[World]:
    # Зовнішні сервіси — фейки: мережі в BDD нема. Зовнішній канал чату — теж фейк.
    streamer, channel = FakeStreamer(clock), FakeMessenger()
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: catalog)
    monkeypatch.setattr("bootstrap.container.TorrServer", lambda **_: streamer)
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: downloads
    )
    monkeypatch.setattr("bootstrap.container.ProwlarrIndex", lambda **_: index)
    monkeypatch.setattr("bootstrap.container.Ffprobe", lambda **_: probe)
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    monkeypatch.setattr("bootstrap.container.build_messenger", lambda *_: channel)
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
        chat_channel="telegram",
        telegram_bot_token=SecretStr("123456:bot-token-for-bdd"),
        telegram_chat_id="-1001234567890",
    )
    app = create_app(settings)
    with TestClient(app, base_url="http://192.168.1.20:8000") as client:
        yield World(
            client, container_of(app), clock, index, catalog, streamer, probe, channel
        )


# --- Дано ---


@given(parsers.parse('каталог знає "{title}" як "{other}" з постером "{poster}"'))
def catalog_knows(catalog: FakeCatalog, title: str, other: str, poster: str) -> None:
    catalog.matches[title, "en-US"] = TitleMatch(
        tmdb_id=1, kind="movie", title=other, poster=poster, imdb_id="tt1"
    )


@given(
    parsers.parse(
        'назви твору за каталогом: українською "{ua}", англійською "{en}", рік {year:d}'
    )
)
def work_names(catalog: FakeCatalog, ua: str, en: str, year: int) -> None:
    catalog.work = WorkDetails(ua=ua, en=en, year=year)


@given(parsers.parse("тривалість твору за каталогом {minutes:d} хвилин"))
def runtime(catalog: FakeCatalog, minutes: int) -> None:
    catalog.runtime = minutes


@given(parsers.re(r"в кабінеті мови пошуку (?P<codes>.+)$"))
def cabinet_languages(world: World, codes: str) -> None:
    languages = [code.strip().strip('"') for code in codes.split(",")]
    world.client.portal.call(  # type: ignore[union-attr]
        world.container.settings_desk.change, {"languages": languages}
    )


@given(parsers.parse('в кабінеті найнижча якість "{quality}"'))
def cabinet_min_quality(world: World, quality: str) -> None:
    world.client.portal.call(  # type: ignore[union-attr]
        world.container.settings_desk.change, {"min_quality": quality}
    )


@given(parsers.parse("в кабінеті ліміт скачувань {gb:d} ГБ"))
def cabinet_limit(world: World, gb: int) -> None:
    world.client.portal.call(  # type: ignore[union-attr]
        world.container.settings_desk.change, {"download_limit_gb": gb}
    )


@given(
    parsers.parse(
        'у qBittorrent є торент "{name}" категорії "{category}" на {size:d} ГБ, скачано {percent:d}%'
    )
)
def other_torrent(
    downloads: FakeDownloads, name: str, category: str, size: int, percent: int
) -> None:
    downloads.put(
        info_hash_of(name),
        name=name,
        category=category,
        size=size * GB,
        progress=percent / 100,
    )


@given("у файлі нема тривалості")
def file_without_duration(probe: FakeProbe) -> None:
    probe.duration = 0.0


@given("тривалість твору за каталогом невідома")
def runtime_unknown(catalog: FakeCatalog) -> None:
    catalog.runtime = None


@given(parsers.parse('каталог пропонує для «Чекати» твір "{title}" з id {tmdb_id:d}'))
def catalog_offers(catalog: FakeCatalog, title: str, tmdb_id: int) -> None:
    """Точний збіг із запитом: тоді «Чекати» питає «це той твір?», а не дає вибирати."""
    catalog.options[title, "en-US"] = [
        TitleMatch(tmdb_id=tmdb_id, kind="movie", title=title)
    ]


@given("каталог недоступний")
def catalog_down(catalog: FakeCatalog) -> None:
    catalog.down = True


@given(parsers.parse('Prowlarr за запитом "{query}" віддає роздачі:'))
def prowlarr_releases(index: FakeIndex, query: str, datatable: list[list[str]]) -> None:
    header, *rows = datatable
    index.releases[query] = [
        FoundRelease(
            title=row["назва"],
            indexer=row["трекер"],
            link=row["лінк"],
            info_hash=info_hash_of(row["лінк"]),
            seeders=int(row["сіди"]),
            size=int(row.get("ГБ", "10")) * GB,
            page_url=row.get("сторінка", ""),
        )
        for row in (dict(zip(header, values, strict=True)) for values in rows)
    ]


@given("Prowlarr не відповідає")
def prowlarr_down(index: FakeIndex) -> None:
    index.down = True


@given(parsers.parse("TorrServer заміряє {mbps:d} Мбіт/с"))
@when(parsers.parse("TorrServer заміряє {mbps:d} Мбіт/с"))
def streamer_measures(world: World, mbps: int) -> None:
    world.streamer.speeds.append(float(mbps))


@given(parsers.parse('у файлі роздачі "{link}" мови аудіодоріжок: "{language}"'))
def release_language(probe: FakeProbe, link: str, language: str) -> None:
    probe.audio_languages[info_hash_of(link)] = (language,)


@given("qBittorrent не відповідає")
def qbittorrent_down(downloads: FakeDownloads) -> None:
    downloads.down = True


@given(parsers.parse('Prowlarr не знає hash роздачі "{link}"'))
def release_without_hash(index: FakeIndex, link: str) -> None:
    for query, found in index.releases.items():
        index.releases[query] = [
            replace(r, info_hash="") if r.link == link else r for r in found
        ]


@given("ffprobe знову читає файли")
@when("ffprobe знову читає файли")
def probe_works(probe: FakeProbe) -> None:
    probe.failing = False


@given("ffprobe не читає файли")
def probe_failing(probe: FakeProbe) -> None:
    probe.failing = True


@given(
    parsers.parse('людина запустила пошук "{query}" на борді й дочекалась результату')
)
def search_done(world: World, query: str) -> None:
    start(world, query)
    assert world.response.status_code == 202, world.response.text
    world.run_everything()


@given(parsers.parse('роздача "{link}" уже на стрімі'))
def release_streaming(world: World, link: str) -> None:
    world.streamer.torrents[info_hash_of(link)] = "Дюна"


@given(
    parsers.parse(
        'твір "{title}" з id {tmdb_id:d} уже на стрімі роздачею "{link}", якої нема у видачі'
    )
)
def work_on_tv(world: World, title: str, tmdb_id: int, link: str) -> None:
    container = world.container

    async def add() -> None:
        author = await container.board_author.resolve()
        work = Work(id=UUID(int=7), kind="movie", title=title, tmdb_id=tmdb_id)
        async with container.unit_of_work() as tx:
            await tx.works.add(work)
            await tx.viewing.add_view(
                View(
                    id=UUID(int=8),
                    user_id=author.id,
                    title=title,
                    quality="1080p",
                    tracker="Toloka",
                    info_hash=info_hash_of(link),
                    watched_at=world.clock.now(),
                    work_id=work.id,
                )
            )
            await tx.commit()

    world.client.portal.call(add)  # type: ignore[union-attr]
    world.streamer.torrents[info_hash_of(link)] = title


@given(
    parsers.parse(
        'твір "{title}" з id {tmdb_id:d} скачано роздачею "{link}", торент у qBittorrent скачано повністю'
    )
)
def work_downloaded(
    world: World, downloads: FakeDownloads, title: str, tmdb_id: int, link: str
) -> None:
    container = world.container

    async def add() -> None:
        author = await container.board_author.resolve()
        work = Work(id=UUID(int=7), kind="movie", title=title, tmdb_id=tmdb_id)
        async with container.unit_of_work() as tx:
            await tx.works.add(work)
            await tx.viewing.add_view(
                View(
                    id=UUID(int=8),
                    user_id=author.id,
                    title=title,
                    quality="1080p",
                    tracker="Toloka",
                    info_hash=info_hash_of(link),
                    watched_at=world.clock.now(),
                    downloaded=True,
                    work_id=work.id,
                )
            )
            await tx.commit()

    world.client.portal.call(add)  # type: ignore[union-attr]
    downloads.put(info_hash_of(link), name=title, progress=1.0)


# --- Коли ---


def _last(world: World) -> str:
    """Запит останнього запущеного пошуку."""
    assert world.ids, "пошук не запущено"
    return next(reversed(world.ids))


def start(world: World, query: str) -> None:
    world.response = world.client.post(BOARD_PATH, json={"query": query})
    if world.response.status_code == 202:
        world.ids[query] = world.response.json()["id"]


@when(parsers.parse('людина запускає пошук "{query}" на борді'))
def search_started(world: World, query: str) -> None:
    start(world, query)


@when("воркер виконує пошук")
def run_search(world: World) -> None:
    world.run_jobs((SEARCH_JOB,))


@when(parsers.parse("воркер виконує {count:d} перевірки роздач"))
def run_checks(world: World, count: int) -> None:
    world.run_jobs((SEARCH_CHECK_JOB,), limit=count)


@when("воркер виконує всі задачі пошуку")
def run_all(world: World) -> None:
    world.run_everything()


@when("виклики читання файлів забуто")
def forget_reads(world: World) -> None:
    """Далі сценарій дивиться лише на те, що прочитано після цього."""
    world.probe.calls.clear()


def _release_row(link: str) -> SearchRow:
    return SearchRow(
        title="Дюна: Частина друга 2024 1080p WEB-DL",
        link=link,
        indexer="Toloka",
        size=20 * GB,
        seeders=100,
        res="1080p",
        source="web-dl",
        hdr="SDR",
        ua=False,
        advice="",
        info_hash=info_hash_of(link),
    )


@when(parsers.parse('два читання файлу "{link}" йдуть одночасно'))
def two_reads(world: World, link: str) -> None:
    """Обидва доходять до ffprobe раніше, ніж будь-яке встигне щось записати."""
    check_file = world.container.search_check.check_file
    arrived = asyncio.Event()
    reading = 0

    async def hold() -> None:
        nonlocal reading
        reading += 1
        if reading >= 2:
            arrived.set()
        await asyncio.wait_for(arrived.wait(), 5)

    async def run() -> None:
        world.probe.on_probe = hold
        row = _release_row(link)
        world.checks = list(
            await asyncio.gather(check_file.execute(row), check_file.execute(row))
        )
        world.probe.on_probe = None

    world.client.portal.call(run)  # type: ignore[union-attr]


@when(parsers.parse('файл "{link}" читається ще раз'))
def read_again(world: World, link: str) -> None:
    check_file = world.container.search_check.check_file
    world.checks = [world.client.portal.call(check_file.execute, _release_row(link))]  # type: ignore[union-attr]


@given(parsers.parse("проходить {hours:d} годин"))
@when(parsers.parse("проходить {hours:d} годин"))
def hours_pass(world: World, hours: int) -> None:
    world.clock.advance(timedelta(hours=hours))


@given(parsers.parse("проходить {minutes:d} хвилин"))
@when(parsers.parse("проходить {minutes:d} хвилин"))
def minutes_pass(world: World, minutes: int) -> None:
    world.clock.advance(timedelta(minutes=minutes))


@when(parsers.parse('борда читає пошук "{query}"'))
def read_search(world: World, query: str) -> None:
    world.views.append(world.get(query))


@when(parsers.parse('борда читає пошук "{query}" ще раз'))
def read_search_again(world: World, query: str) -> None:
    world.views.append(world.get(query))


@when(parsers.parse('борда читає пошук з ідентифікатором "{search_id}"'))
def read_unknown(world: World, search_id: str) -> None:
    world.response = world.client.get(f"{BOARD_PATH}/{search_id}")


def press(
    world: World,
    number: int,
    action: str,
    *,
    confirmed: bool = False,
    replace: bool = False,
) -> None:
    last = _last(world)
    world.response = world.client.post(
        f"{BOARD_PATH}/{world.ids[last]}/rows/{number}",
        json={"action": action, "confirmed": confirmed, "replace_confirmed": replace},
    )


def _number(world: World, quality: str, source: str) -> int:
    last = _last(world)
    return int(world.row(last, quality, source)["n"])


@when(parsers.parse('людина тисне «Стрімити» в рядку "{quality}" "{source}"'))
def stream_row(world: World, quality: str, source: str) -> None:
    press(world, _number(world, quality, source), "stream")


@when(
    parsers.parse(
        'людина тисне «Стрімити» в рядку "{quality}" "{source}" з підтвердженням'
    )
)
def stream_row_confirmed(world: World, quality: str, source: str) -> None:
    press(world, _number(world, quality, source), "stream", confirmed=True)


@when(
    parsers.parse(
        'людина тисне «Стрімити» в рядку "{quality}" "{source}" з підтвердженням заміни'
    )
)
def stream_row_replace_confirmed(world: World, quality: str, source: str) -> None:
    press(world, _number(world, quality, source), "stream", replace=True)


@when(
    parsers.parse(
        'людина тисне «Скачати» в рядку "{quality}" "{source}" з підтвердженням'
    )
)
def download_row_confirmed(world: World, quality: str, source: str) -> None:
    press(world, _number(world, quality, source), "download", confirmed=True)


@when(parsers.parse("людина тисне «Стрімити» в рядку з номером {number:d}"))
def stream_number(world: World, number: int) -> None:
    press(world, number, "stream")


@when(
    parsers.parse(
        "людина тисне «Стрімити» в рядку з номером {number:d} з підтвердженням"
    )
)
def stream_number_confirmed(world: World, number: int) -> None:
    press(world, number, "stream", confirmed=True)


@when("людина тисне «Чекати»")
def wait_pressed(world: World) -> None:
    last = _last(world)
    world.response = world.client.get(f"{BOARD_PATH}/{world.ids[last]}/wait")


@when(parsers.parse("людина підтверджує «Чекати» для твору з id {tmdb_id:d}"))
def wait_confirmed(world: World, tmdb_id: int) -> None:
    last = _last(world)
    world.response = world.client.post(
        f"{BOARD_PATH}/{world.ids[last]}/wait",
        json={"tmdb_id": tmdb_id, "kind": "movie"},
    )


# --- Тоді ---


@then("ffprobe нічого не читав")
def probe_untouched(world: World) -> None:
    assert world.probe.calls == []


@then(parsers.parse("ffprobe читав файл {count:d} раз"))
def probe_read(world: World, count: int) -> None:
    assert len(world.probe.calls) == count


@then(
    parsers.re(r"у памʼяті прочитаних доріжок (?P<count>\d+) (?:запис|записи|записів)$")
)
def remembered_count(world: World, count: str) -> None:
    async def count_rows() -> int:
        async with world.container.engine.connect() as conn:
            found = await conn.execute(text("SELECT count(*) FROM release_files"))
            return int(found.scalar_one())

    assert world.client.portal.call(count_rows) == int(count)  # type: ignore[union-attr]


@then("обидва читання дали висновок")
def both_read(world: World) -> None:
    assert [c.analysis.verdict for c in world.checks] == [Verdict.STREAM_OK] * 2


@then(parsers.parse('версія "{quality}" "{source}" має швидкість {mbps:d} Мбіт/с'))
def version_speed(world: World, quality: str, source: str, mbps: int) -> None:
    assert _version(world, quality, source)["have_mbps"] == mbps


@then("відповідь 202 з ідентифікатором пошуку")
def accepted(world: World) -> None:
    assert world.response.status_code == 202, world.response.text
    assert len(world.response.json()["id"]) == 32


@then("Prowlarr ще не питали")
def index_untouched(world: World) -> None:
    assert world.index.queries == []


@then(parsers.re(r"Prowlarr питали лише про (?P<queries>.+)$"))
def index_asked_only(world: World, queries: str) -> None:
    assert world.index.queries == [q.strip().strip('"') for q in queries.split(",")]


@then(parsers.parse('відповідь 422 з текстом "{text}"'))
def refused(world: World, text: str) -> None:
    assert world.response.status_code == 422
    assert world.response.json()["message"] == text


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


@then(parsers.parse('стан пошуку "{query}" — "{state}"'))
def state_is(world: World, query: str, state: str) -> None:
    assert world.get(query)["status"] == state


@then(
    parsers.parse(
        'стан пошуку "{query}" — "{state}", перевірено {checked:d} зі {total:d}'
    )
)
def progress_is(world: World, query: str, state: str, checked: int, total: int) -> None:
    body = world.get(query)
    assert (body["status"], body["checked"], body["total"]) == (state, checked, total)


@then("обидві відповіді однакові")
def same_views(world: World) -> None:
    assert world.views[-1] == world.views[-2]


@then(parsers.parse('заголовок пошуку "{title}" {year:d} з постером "{poster}"'))
def heading(world: World, title: str, year: int, poster: str) -> None:
    body = world.views[-1]
    assert (body["title"], body["year"], body["poster"]) == (title, year, poster)


@then(parsers.parse('пошук "{query}" має {count:d} роздач'))
def row_count(world: World, query: str, count: int) -> None:
    assert len(world.rows(world.get(query))) == count


@then(parsers.parse("пошук має {count:d} роздач"))
def last_row_count(world: World, count: int) -> None:
    last = _last(world)
    assert len(world.rows(world.get(last))) == count


@then(parsers.parse('групи пошуку "{query}":'))
def groups_are(world: World, query: str, datatable: list[list[str]]) -> None:
    header, *rows = datatable
    expected = [dict(zip(header, values, strict=True)) for values in rows]
    actual = []
    for group in world.get(query)["groups"]:
        picks = {row["mark"]: row["quality"] for row in group["rows"]}
        actual.append(
            {
                "група": group["heading"],
                "▶️ стрім": picks.get("stream", ""),
                "⬇️ скачати": picks.get("download", ""),
            }
        )
    assert actual == expected


@then(
    parsers.parse(
        'у відповіді нема інших варіантів: лише "{q1}" "{s1}", "{q2}" "{s2}" '
        'і «найкраще для скачування» "{q3}" "{s3}"'
    )
)
def only_group_rows(
    world: World, q1: str, s1: str, q2: str, s2: str, q3: str, s3: str
) -> None:
    body = world.get(_last(world))
    assert "others" not in body
    actual = sorted(
        (row["quality"], row["source"]) for row in world.rows(body).values()
    )
    assert actual == sorted([(q1, s1), (q2, s2), (q3, s3)])


@then(parsers.parse('роздача "{quality}" "{source}" має відзнаку "{badge}"'))
def has_badge(world: World, quality: str, source: str, badge: str) -> None:
    last = _last(world)
    assert world.row(last, quality, source)["badge"] == badge


@then(parsers.parse('роздача "{quality}" "{source}" без відзнаки'))
def no_badge(world: World, quality: str, source: str) -> None:
    last = _last(world)
    assert world.row(last, quality, source)["badge"] is None


@then("жодна роздача не має відзнаки")
def nothing_badged(world: World) -> None:
    last = _last(world)
    rows = world.rows(world.get(last))
    assert rows
    assert all(row["badge"] is None for row in rows.values())


@then(
    parsers.parse('роздача "{quality}" "{source}" має попередження про можливі паузи')
)
def has_pauses(world: World, quality: str, source: str) -> None:
    last = _last(world)
    assert "паузи" in (world.row(last, quality, source)["warning"] or "")


@then(parsers.parse('роздача "{quality}" "{source}" без попередження про паузи'))
def no_pauses(world: World, quality: str, source: str) -> None:
    last = _last(world)
    assert world.row(last, quality, source)["warning"] is None


@then(parsers.parse('«Найкраще для скачування» — одна роздача "{quality}" "{source}"'))
def best_download(world: World, quality: str, source: str) -> None:
    last = _last(world)
    body = world.get(last)
    best = body["best_download"]
    assert (best["quality"], best["source"]) == (quality, source)
    flagged = [r for r in world.rows(body).values() if r["best_download"]]
    assert [r["n"] for r in flagged] == [best["n"]]


@then("у видачі одна роздача з порадою «скачати», і саме вона позначена")
def download_advice(world: World) -> None:
    last = _last(world)
    rows = world.rows(world.get(last)).values()
    assert [r["n"] for r in rows if "скачати" in r["reason"]] == [
        r["n"] for r in rows if r["best_download"]
    ]
    assert sum("скачати" in r["reason"] for r in rows) == 1


@then(
    parsers.parse(
        'роздача "{quality}" "{source}" показує швидкість {have:d} і потребу {need} Мбіт/с, '
        'розмір {size:d} ГБ і причину "{reason}"'
    )
)
def row_details(
    world: World,
    quality: str,
    source: str,
    have: int,
    need: str,
    size: int,
    reason: str,
) -> None:
    last = _last(world)
    row = world.row(last, quality, source)
    assert row["have_mbps"] == have
    assert row["need_mbps"] == float(need)
    assert row["size"] == size * GB
    assert row["reason"] == reason


@then(parsers.parse('текст пошуку "{text}"'))
def search_text(world: World, text: str) -> None:
    last = _last(world)
    assert world.get(last)["message"] == text


@then("у відповіді нема лінків на завантаження, ключів і hash")
def no_secrets(world: World) -> None:
    text = world.response.text
    for forbidden in ("link", "apikey", info_hash_of("a"), "indexer"):
        assert forbidden not in text, forbidden


@then(parsers.parse('у Telegram прийшов результат "{title}"'))
def telegram_got(world: World, title: str) -> None:
    assert title in [message.title for message in world.channel.sent]


@when(parsers.parse('роздачу "{link}" додали на стрім у Telegram'))
def added_in_telegram(world: World, link: str) -> None:
    world.streamer.torrents[info_hash_of(link)] = "Дюна"


@then(parsers.parse('роздача "{quality}" "{source}" позначена як додана'))
def marked_added(world: World, quality: str, source: str) -> None:
    last = _last(world)
    assert world.row(last, quality, source)["added"] == "✅ вже на стрімі"


@then(parsers.parse('роздача "{quality}" "{source}" не позначена як додана'))
def not_marked_added(world: World, quality: str, source: str) -> None:
    last = _last(world)
    assert world.row(last, quality, source)["added"] is None


@then(parsers.parse('відповідь {status:d} зі станом "{state}"'))
def status_and_state(world: World, status: int, state: str) -> None:
    assert world.response.status_code == status, world.response.text
    assert world.response.json()["status"] == state


@then(parsers.parse('відповідь {status:d} зі станом "{state}" і позначкою "{label}"'))
def status_state_label(world: World, status: int, state: str, label: str) -> None:
    assert world.response.status_code == status, world.response.text
    body = world.response.json()
    assert (body["status"], body["added"]) == (state, label)


@then(parsers.parse('відповідь 409 з кодом "{code}"'))
def conflict_code(world: World, code: str) -> None:
    assert world.response.status_code == 409, world.response.text
    assert world.response.json()["code"] == code


@then(parsers.parse('відповідь 409 з текстом "{text}"'))
def conflict_text(world: World, text: str) -> None:
    assert world.response.status_code == 409, world.response.text
    assert world.response.json()["message"] == text


@then(
    parsers.parse('в черзі одна задача "{kind}" для цього пошуку з каналом "{channel}"')
)
def one_job(world: World, kind: str, channel: str) -> None:
    last = _last(world)
    jobs = _queued(world, kind)
    assert len(jobs) == 1, jobs
    assert jobs[0]["search_id"] == world.ids[last]
    assert jobs[0]["channel"] == channel


@then(parsers.parse('у черзі нема задач "{kind}"'))
def no_jobs(world: World, kind: str) -> None:
    assert _queued(world, kind) == []


def _queued(world: World, kind: str) -> list[dict[str, Any]]:
    async def read() -> list[dict[str, Any]]:
        queue = world.queue(kind)
        found: list[dict[str, Any]] = []
        claimed = []
        while (job := await queue.claim("peek")) is not None:
            found.append(dict(job.payload))
            claimed.append(job)
        for job in claimed:
            await queue.requeue(job.id, attempt=job.attempts)
        return found

    return world.client.portal.call(read)  # type: ignore[union-attr]


@then(parsers.parse('у пошуку підказка "{hint}"'))
def has_hint(world: World, hint: str) -> None:
    last = _last(world)
    assert world.get(last)["on_tv"] == {"hint": hint}


@then("у пошуку нема підказки «Уже на телевізорі»")
def no_hint(world: World) -> None:
    last = _last(world)
    assert world.get(last)["on_tv"] is None


@then(parsers.parse('пропозиція «Чекати»: підтвердити твір "{title}" з id {tmdb_id:d}'))
def wait_proposal(world: World, title: str, tmdb_id: int) -> None:
    assert world.response.status_code == 200, world.response.text
    body = world.response.json()
    assert body["status"] == "confirm"
    assert (body["work"]["title"], body["work"]["tmdb_id"]) == (title, tmdb_id)


@then(
    parsers.parse(
        'пропозиція «Чекати»: вибрати з варіантів, перший "{title}" з id {tmdb_id:d}'
    )
)
def wait_choice(world: World, title: str, tmdb_id: int) -> None:
    assert world.response.status_code == 200, world.response.text
    body = world.response.json()
    assert body["status"] == "choose"
    assert (body["options"][0]["title"], body["options"][0]["tmdb_id"]) == (
        title,
        tmdb_id,
    )


@then(parsers.parse('пропозиція «Чекати» не вдалась зі словами "{text}"'))
def wait_failed(world: World, text: str) -> None:
    assert world.response.status_code == 200, world.response.text
    body = world.response.json()
    assert body["status"] == "catalog_down"
    assert text in body["message"]


@then("у листі очікування нема записів")
def waitlist_empty(world: World) -> None:
    async def read() -> int:
        async with world.container.unit_of_work() as tx:
            return len(await tx.waitlist.all())

    assert world.client.portal.call(read) == 0  # type: ignore[union-attr]


@then("у листі очікування один запис")
def waitlist_has_one(world: World) -> None:
    async def read() -> int:
        async with world.container.unit_of_work() as tx:
            return len(await tx.waitlist.all())

    assert world.client.portal.call(read) == 1  # type: ignore[union-attr]


@then(parsers.parse('група "{heading}" має рядок про місце "{text}"'))
def group_space_line(world: World, heading: str, text: str) -> None:
    last = _last(world)
    groups = {g["heading"]: g for g in world.get(last)["groups"]}
    assert groups[heading].get("space_line") == text


@then(parsers.parse('борда показує групу "{heading}" без роздач'))
def group_without_rows(world: World, heading: str) -> None:
    last = _last(world)
    body = world.get(last)
    assert [(g["heading"], g["rows"]) for g in body["groups"]] == [(heading, [])]
    assert body["message"] != "Нічого придатного."


@then("у Telegram нема ходу пошуку")
def telegram_no_progress(world: World) -> None:
    """Підтвердження «шукаю» шле лише чат: з борди нема що правити й задач ходу пошуку."""
    assert world.channel.sent, "у Telegram нічого не прийшло"
    assert not [m for m in world.channel.sent if "Зрозумів, шукаю" in m.text]
    assert world.channel.edits == []

    async def queued() -> int:
        async with world.container.engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT id FROM jobs WHERE kind = 'search_progress'")
            )
            return len(rows.all())

    assert world.client.portal.call(queued) == 0  # type: ignore[union-attr]


@then("у Telegram нікого не тегнули й повідомлення про завершення нема")
def telegram_no_mention(world: World) -> None:
    assert world.channel.sent, "у Telegram нічого не прийшло"
    assert [m.mention for m in world.channel.sent] == [None] * len(world.channel.sent)
    assert not [m for m in world.channel.sent if "завершено" in m.text]


# --- Пошук за вибраним тайтлом ---

KINDS: dict[str, Literal["movie", "tv"]] = {"фільм": "movie", "серіал": "tv"}


@given(parsers.parse('каталог знає фільм "{title}" {year:d} року з id {tmdb_id:d}'))
def catalog_movie(catalog: FakeCatalog, title: str, year: int, tmdb_id: int) -> None:
    catalog.titles["movie", tmdb_id] = TitleMatch(
        tmdb_id=tmdb_id, kind="movie", title=title, year=year, imdb_id=f"tt{tmdb_id}"
    )
    catalog.years[tmdb_id] = year


@given(
    parsers.parse('каталог знає серіал "{title}" з id {tmdb_id:d}, сезони {seasons}')
)
def catalog_series(
    catalog: FakeCatalog, title: str, tmdb_id: int, seasons: str
) -> None:
    numbers = {int(number) for number in seasons.split(",")}
    catalog.titles["tv", tmdb_id] = TitleMatch(
        tmdb_id=tmdb_id, kind="tv", title=title, year=2023, imdb_id=f"tt{tmdb_id}"
    )
    catalog.seasons = numbers
    catalog.season = max(numbers)


def start_titled(
    world: World, query: str, tmdb_id: int, kind: str, season: int | None
) -> None:
    body: dict[str, Any] = {"query": query, "tmdb_id": tmdb_id, "kind": KINDS[kind]}
    if season is not None:
        body["season"] = season
    world.response = world.client.post(BOARD_PATH, json=body)
    if world.response.status_code == 202:
        world.ids[query] = world.response.json()["id"]


@given(parsers.parse('у каталозі в тайтла {tmdb_id:d} постер "{poster}"'))
def catalog_poster(catalog: FakeCatalog, tmdb_id: int, poster: str) -> None:
    for key, match in catalog.titles.items():
        if key[1] == tmdb_id:
            catalog.titles[key] = replace(match, poster=poster)


@when(
    parsers.parse(
        'людина запускає пошук "{query}" на борді з тайтлом {tmdb_id:d} ({kind})'
    )
)
def titled_started(world: World, query: str, tmdb_id: int, kind: str) -> None:
    start_titled(world, query, tmdb_id, kind, None)


@when(
    parsers.parse(
        'людина запускає пошук "{query}" на борді з тайтлом {tmdb_id:d} ({kind}), сезон {season:d}'
    )
)
def titled_season_started(
    world: World, query: str, tmdb_id: int, kind: str, season: int
) -> None:
    start_titled(world, query, tmdb_id, kind, season)


@given(
    parsers.parse(
        'людина запустила пошук "{query}" на борді з тайтлом {tmdb_id:d} ({kind}) і дочекалась результату'
    )
)
def titled_done(world: World, query: str, tmdb_id: int, kind: str) -> None:
    start_titled(world, query, tmdb_id, kind, None)
    assert world.response.status_code == 202, world.response.text
    world.run_everything()


@given(
    parsers.parse(
        'людина запустила пошук "{query}" на борді з тайтлом {tmdb_id:d} ({kind}), сезон {season:d} і дочекалась результату'
    )
)
def titled_season_done(
    world: World, query: str, tmdb_id: int, kind: str, season: int
) -> None:
    start_titled(world, query, tmdb_id, kind, season)
    assert world.response.status_code == 202, world.response.text
    world.run_everything()


@then(
    parsers.parse(
        "видача називає вибраний тайтл {tmdb_id:d} ({kind}), сезон {season:d}"
    )
)
def view_names_title(world: World, tmdb_id: int, kind: str, season: int) -> None:
    body = world.get(_last(world))
    assert (
        body.get("chosen"),
        body.get("tmdb_id"),
        body.get("kind"),
        body.get("season", "нема"),
    ) == (
        True,
        tmdb_id,
        KINDS[kind],
        season,
    )


@then(parsers.parse("видача називає вибраний тайтл {tmdb_id:d} ({kind}), без сезону"))
def view_names_title_without_season(world: World, tmdb_id: int, kind: str) -> None:
    body = world.get(_last(world))
    assert (
        body.get("chosen"),
        body.get("tmdb_id"),
        body.get("kind"),
        body.get("season", "нема"),
    ) == (
        True,
        tmdb_id,
        KINDS[kind],
        None,
    )


@then(parsers.parse('заголовок пошуку "{title}" {year:d} без постера'))
def heading_without_poster(world: World, title: str, year: int) -> None:
    body = world.views[-1]
    assert (body["title"], body["year"], body["poster"]) == (title, year, None)


@then(parsers.parse('сторінка пошуку "{query}" без постера, року й типу'))
def page_without_title_data(world: World, query: str) -> None:
    body = world.get(query)
    assert (
        body["title"],
        body["poster"],
        body["year"],
        body["kind"],
        body["tmdb_id"],
        body["chosen"],
    ) == (query, None, None, None, None, False)


@then("видача не називає вибраного тайтла")
def view_names_no_title(world: World) -> None:
    body = world.get(_last(world))
    assert (body.get("chosen"), body.get("season", "нема")) == (False, None)


@then(parsers.parse("видача каже, що вільно {gigabytes:d} ГБ"))
def view_free_space(world: World, gigabytes: int) -> None:
    assert world.get(_last(world)).get("space_left") == gigabytes * 1024**3


@when(parsers.parse('людина запускає пошук "{query}" на борді лише з id {tmdb_id:d}'))
def id_without_kind(world: World, query: str, tmdb_id: int) -> None:
    world.response = world.client.post(
        BOARD_PATH, json={"query": query, "tmdb_id": tmdb_id}
    )


def start_in_chat(
    world: World, query: str, tmdb_id: int, kind: str, season: int | None
) -> None:
    async def go() -> None:
        author = await world.container.board_author.resolve()
        await world.container.handle_chat_message.start_search.execute(
            query,
            author.id,
            Channel.TELEGRAM,
            Selection(tmdb_id=tmdb_id, kind=KINDS[kind], season=season),
        )

    world.client.portal.call(go)  # type: ignore[union-attr]
    queued = _queued(world, SEARCH_JOB)
    assert len(queued) == 1, queued
    world.chat_id = UUID(queued[0]["search_id"])


@when(
    parsers.parse(
        'людина запускає в чаті пошук "{query}" з тайтлом {tmdb_id:d} ({kind})'
    )
)
def chat_titled_started(world: World, query: str, tmdb_id: int, kind: str) -> None:
    start_in_chat(world, query, tmdb_id, kind, None)


@when(
    parsers.parse(
        'людина запускає в чаті пошук "{query}" з тайтлом {tmdb_id:d} ({kind}), сезон {season:d}'
    )
)
def chat_titled_season_started(
    world: World, query: str, tmdb_id: int, kind: str, season: int
) -> None:
    start_in_chat(world, query, tmdb_id, kind, season)


@when("людина тисне «Чекати» в чаті")
def chat_wait_pressed(world: World) -> None:
    async def go() -> None:
        author = await world.container.board_author.resolve()
        async with world.container.engine.connect() as conn:
            found = await conn.execute(
                text("SELECT id FROM searches ORDER BY created_at DESC LIMIT 1")
            )
            search_id = found.scalar_one()
        async with world.container.unit_of_work() as tx:
            record = await tx.searches.get(search_id)
        assert record is not None
        await world.container.search_desk.waiting.execute(record, author.id)

    world.client.portal.call(go)  # type: ignore[union-attr]


@when(parsers.parse("людина підтверджує «Чекати» для серіалу з id {tmdb_id:d}"))
def wait_series_confirmed(world: World, tmdb_id: int) -> None:
    last = _last(world)
    world.response = world.client.post(
        f"{BOARD_PATH}/{world.ids[last]}/wait",
        json={"tmdb_id": tmdb_id, "kind": "tv"},
    )


def _stored_titles(world: World, search_id: UUID) -> list[str]:
    async def read() -> list[str]:
        async with world.container.unit_of_work() as tx:
            record = await tx.searches.get(search_id)
        assert record is not None
        return sorted(row.title for row in record.rows)

    return world.client.portal.call(read)  # type: ignore[union-attr]


@then(parsers.parse('у пошуку лише роздача "{release}"'))
def only_release(world: World, release: str) -> None:
    assert _stored_titles(world, UUID(world.ids[_last(world)])) == [release]


@then(parsers.parse('у пошуку з чату лише роздача "{release}"'))
def chat_only_release(world: World, release: str) -> None:
    assert world.chat_id is not None, "пошук у чаті не запускали"
    assert _stored_titles(world, world.chat_id) == [release]


@then(parsers.parse('відповідь 503 з кодом "{code}"'))
def unavailable_code(world: World, code: str) -> None:
    assert world.response.status_code == 503, world.response.text
    assert world.response.json()["code"] == code


def _asked(world: World, query: str, count: int) -> None:
    assert world.index.queries.count(query) == count, world.index.queries
    assert set(world.index.queries) == {query}, world.index.queries


@then(parsers.parse('Prowlarr питали про "{query}" {count:d} раз'))
def asked_once(world: World, query: str, count: int) -> None:
    _asked(world, query, count)


@then(parsers.parse('Prowlarr питали про "{query}" {count:d} рази'))
def asked_twice(world: World, query: str, count: int) -> None:
    _asked(world, query, count)


@then("автору чату прийшов результат")
def chat_got_result(world: World) -> None:
    mentioned = [m for m in world.channel.sent if m.mention is not None]
    assert len(mentioned) == 1, [m.text for m in world.channel.sent]


@then(
    parsers.parse(
        'пропозиція «Чекати»: вибраний твір "{title}" з id {tmdb_id:d} без запитання'
    )
)
def wait_chosen(world: World, title: str, tmdb_id: int) -> None:
    assert world.response.status_code == 200, world.response.text
    body = world.response.json()
    assert body["status"] == "chosen"
    assert (body["work"]["title"], body["work"]["tmdb_id"]) == (title, tmdb_id)


@then(
    parsers.parse(
        'пропозиція «Чекати»: вибраний серіал "{title}" з id {tmdb_id:d}, сезон {season:d}, без запитання'
    )
)
def wait_chosen_series(world: World, title: str, tmdb_id: int, season: int) -> None:
    assert world.response.status_code == 200, world.response.text
    body = world.response.json()
    assert body["status"] == "chosen"
    assert (body["work"]["title"], body["work"]["tmdb_id"], body["season"]) == (
        title,
        tmdb_id,
        season,
    )


@then(parsers.parse("у листі очікування один запис про сезон {season:d}"))
def waitlist_season(world: World, season: int) -> None:
    async def read() -> list[int | None]:
        async with world.container.unit_of_work() as tx:
            return [entry.season for entry in await tx.waitlist.all()]

    assert world.client.portal.call(read) == [season]  # type: ignore[union-attr]


@then("бот не питав, чи це той твір")
def no_question(world: World) -> None:
    assert not [m for m in world.channel.sent if "Це той" in m.text]


@then(parsers.parse("у пошуку роздачі: {titles}"))
def stored_releases(world: World, titles: str) -> None:
    expected = sorted(title.strip().strip('"') for title in titles.split('", "'))
    assert _stored_titles(world, UUID(world.ids[_last(world)])) == expected


@then("каталог за id не питали")
def catalog_by_id_untouched(world: World) -> None:
    assert world.catalog.by_ids == []


@given(
    parsers.parse(
        'у базі є запис пошуку "{query}", створений до оновлення, з роздачею "{release}"'
    )
)
def legacy_search(world: World, query: str, release: str) -> None:
    """Запис, яким його писали до вибору тайтла: у даних нема `chosen` і `season`."""
    row = SearchRow(
        title=release,
        link="https://tracker.example/legacy",
        indexer="Toloka",
        size=10 * GB,
        seeders=5,
        res="1080p",
        source="WEB-DL",
        hdr="SDR",
        ua=True,
        advice="stream",
        check="ok",
        langs="ukr",
    )
    data = {
        "rows": [asdict(row)],
        "rated": False,
        "trailers": 0,
        "notes": [],
        "title": "Дюна",
        "year": 2021,
        "match": {"tmdb_id": 22, "kind": "movie", "title": "Дюна"},
        "channel": "board",
        "languages": ["uk"],
        "reuse_key": "",
    }
    search_id = UUID(int=0x5EA2C4)

    async def insert() -> None:
        async with world.container.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO searches (id, created_at, query, message_id, data)"
                    " VALUES (:id, :created, :query, '', CAST(:data AS jsonb))"
                ),
                {
                    "id": search_id,
                    "created": world.clock.now(),
                    "query": query,
                    "data": json.dumps(data),
                },
            )

    world.client.portal.call(insert)  # type: ignore[union-attr]
    world.ids[query] = search_id.hex


# --- Факти файлу й серії версії (SL-241) ---


@given(parsers.parse('у роздачі "{link}" є серії сезону {season:d}: {count:d}'))
def release_episodes(world: World, link: str, season: int, count: int) -> None:
    files = world.streamer.files_by_hash.setdefault(info_hash_of(link), [])
    files.extend(
        TorrentFile(
            len(files) + 1, 900 * 1024**2, f"Show/Show.S{season:02d}E{n:02d}.mkv"
        )
        for n in range(1, count + 1)
    )


@given(
    parsers.parse('у базі є пошук "{query}" з роздачею "{title}" без прочитаного файлу')
)
def saved_search_without_file(world: World, query: str, title: str) -> None:
    record = SearchRecord(
        id=UUID(int=0x5EA2C5),
        query=query,
        created_at=world.clock.now(),
        message_id="",
        rows=(checked(title=title),),
        rated=True,
        languages=("uk",),
        space_left=100 * GB,
        space_counted=True,
        finished_at=world.clock.now(),
    )

    async def save() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.searches.save(record)
            await tx.commit()

    world.client.portal.call(save)  # type: ignore[union-attr]
    world.ids[query] = record.id.hex


@given(
    parsers.parse(
        'запис пошуку "{query}" збережено до оновлення: без поля серій у рядках'
    )
)
def record_saved_before(world: World, query: str) -> None:
    async def strip() -> None:
        async with world.container.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE searches SET data = jsonb_set(data, '{rows}',"
                    " (SELECT jsonb_agg(r - 'episodes') FROM jsonb_array_elements(data->'rows') r))"
                    " WHERE id = :id"
                ),
                {"id": UUID(world.ids[query])},
            )

    world.client.portal.call(strip)  # type: ignore[union-attr]


def _version(world: World, quality: str, source: str) -> dict[str, Any]:
    return world.row(_last(world), quality, source)


@then(parsers.parse('версія "{quality}" "{source}" має факти:'))
def version_has_facts(world: World, quality: str, source: str, docstring: str) -> None:
    assert _version(world, quality, source)["facts"] == json.loads(docstring)


@then(parsers.parse('версія "{quality}" "{source}" не має фактів'))
def version_without_facts(world: World, quality: str, source: str) -> None:
    assert _version(world, quality, source)["facts"] is None


@then(parsers.parse('версія "{quality}" "{source}" не має даних про серії'))
def version_without_episodes(world: World, quality: str, source: str) -> None:
    assert _version(world, quality, source)["episodes"] is None


@then(
    parsers.re(
        r'версія "(?P<quality>[^"]+)" "(?P<source>[^"]+)" має серії: є (?P<have>\d+), усього (?P<total>\d+|невідомо), джерело "(?P<origin>\w+)"'
    )
)
def version_has_episodes(
    world: World, quality: str, source: str, have: str, total: str, origin: str
) -> None:
    assert _version(world, quality, source)["episodes"] == {
        "have": int(have),
        "total": None if total == "невідомо" else int(total),
        "source": origin,
    }


@given(parsers.parse("за TMDB у сезоні {count:d} серій"))
def season_total(catalog: FakeCatalog, count: int) -> None:
    catalog.episodes = count


# --- Мови версії за файлом (features/board_search_language_*.feature) ---


@given(parsers.parse('у файлі роздачі "{link}" доріжки без назв: {tracks}'))
def release_tracks_without_titles(probe: FakeProbe, link: str, tracks: str) -> None:
    """Кожна доріжка — `"код"` чи `без мови`; назв у доріжок нема."""
    hashed = info_hash_of(link)
    probe.audio_languages[hashed] = tuple(
        None if item.strip() == "без мови" else item.strip().strip('"')
        for item in tracks.split(",")
    )
    probe.audio_titles[hashed] = None


@given(parsers.parse('файл роздачі "{link}" не читається'))
def release_unreadable(probe: FakeProbe, link: str) -> None:
    probe.unreadable.add(info_hash_of(link))


@then(parsers.parse('версія "{quality}" "{source}" має стан мови "{state}"'))
def version_language_state(world: World, quality: str, source: str, state: str) -> None:
    assert _version(world, quality, source)["language_state"] == state


@then(parsers.parse('версія "{quality}" "{source}" має мови: {codes}'))
def version_languages(world: World, quality: str, source: str, codes: str) -> None:
    expected = [item.strip().strip('"') for item in codes.split(",")]
    assert _version(world, quality, source)["languages"] == expected


@then(parsers.parse('версія "{quality}" "{source}" має доріжки зі станами: {states}'))
def version_track_states(world: World, quality: str, source: str, states: str) -> None:
    expected = [item.strip().strip('"') for item in states.split(",")]
    audio = _version(world, quality, source)["facts"]["audio"]
    assert [track["state"] for track in audio] == expected


@then(
    parsers.parse(
        "сховано: без потрібної мови {no_language:d}, мало сідерів {few_seeders:d}"
    )
)
def hidden_counts(world: World, no_language: int, few_seeders: int) -> None:
    assert world.get(_last(world)).get("hidden") == {
        "no_language": no_language,
        "few_seeders": few_seeders,
    }


@then(parsers.parse('файл роздачі "{link}" не читали'))
def release_not_read(world: World, link: str) -> None:
    assert info_hash_of(link) not in world.streamer.added


@then(parsers.re(r"файли читали по черзі: (?P<links>.+)$"))
def files_read_in_order(world: World, links: str) -> None:
    expected = [info_hash_of(link) for link in re.findall(r'"([^"]+)"', links)]
    assert world.streamer.added == expected


@then(parsers.parse('версія "{quality}" "{source}" не має встановлених мов'))
def version_without_languages(world: World, quality: str, source: str) -> None:
    assert _version(world, quality, source)["languages"] == []


# --- Назва трекера й сторінка версії (features/board_search_page.feature) ---


@given("журнал пише все")
def log_everything(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)


@given(
    parsers.parse(
        'запис пошуку "{query}" збережено до оновлення: без поля сторінки в рядках'
    )
)
def record_saved_before_page(world: World, query: str) -> None:
    async def strip() -> None:
        async with world.container.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE searches SET data = jsonb_set(data, '{rows}',"
                    " (SELECT jsonb_agg(r - 'page_url') FROM jsonb_array_elements(data->'rows') r))"
                    " WHERE id = :id"
                ),
                {"id": UUID(world.ids[query])},
            )

    world.client.portal.call(strip)  # type: ignore[union-attr]


@then(parsers.parse('версія "{quality}" "{source}" має трекер "{name}"'))
def version_tracker(world: World, quality: str, source: str, name: str) -> None:
    assert _version(world, quality, source).get("tracker") == name


@then(parsers.parse('версія "{quality}" "{source}" має сторінку "{url}"'))
def version_page(world: World, quality: str, source: str, url: str) -> None:
    assert _version(world, quality, source).get("page_url") == url


@then(parsers.parse('версія "{quality}" "{source}" не має сторінки'))
def version_without_page(world: World, quality: str, source: str) -> None:
    row = _version(world, quality, source)
    assert "page_url" in row
    assert row["page_url"] is None


@then(parsers.parse('у базі, відповіді борди й журналі нема "{secret}"'))
def secret_nowhere(world: World, caplog: pytest.LogCaptureFixture, secret: str) -> None:
    body = world.get(_last(world))
    assert secret not in json.dumps(body, ensure_ascii=False)

    async def stored() -> str:
        async with world.container.engine.connect() as conn:
            result = await conn.execute(text("SELECT data::text FROM searches"))
            return "\n".join(row[0] for row in result)

    assert secret not in world.client.portal.call(stored)  # type: ignore[union-attr]
    logs = "\n".join(
        record.getMessage()
        for record in caplog.records
        if not record.name.startswith(("httpx", "httpcore", "pytest_bdd", "asyncio"))
    )
    assert secret not in logs


# --- Швидкість і довша перевірка ---


@given("TorrServer не вимірює швидкість")
def streamer_not_measuring(world: World) -> None:
    world.streamer.speeds.clear()


@given("виклики заміру швидкості забуто")
def forget_speed_calls(world: World) -> None:
    world.streamer.speed_waits.clear()


@then("швидкість не міряли")
def speed_not_measured(world: World) -> None:
    assert world.streamer.speed_waits == []


@given(parsers.parse("TorrServer віддає список файлів через {seconds:d} с"))
def files_delay(world: World, seconds: int) -> None:
    world.streamer.files_delay = float(seconds)


@then(parsers.parse('версія "{quality}" "{source}" має джерело швидкості "{kind}"'))
def version_speed_source(world: World, quality: str, source: str, kind: str) -> None:
    assert _version(world, quality, source).get("speed_source") == kind


@then(
    parsers.parse(
        'час заміру версії "{quality}" "{source}" — момент, коли швидкість виміряли'
    )
)
def version_measured_at(world: World, quality: str, source: str) -> None:
    measured = _version(world, quality, source).get("measured_at")
    assert measured is not None, "часу заміру нема"
    assert datetime.fromisoformat(measured) == world.clock.now()


@then(parsers.parse('версія "{quality}" "{source}" без часу заміру'))
def version_without_measured_at(world: World, quality: str, source: str) -> None:
    row = _version(world, quality, source)
    assert "measured_at" in row
    assert row["measured_at"] is None


@then(parsers.parse('версія "{quality}" "{source}" має потребу {need} Мбіт/с'))
def version_need(world: World, quality: str, source: str, need: str) -> None:
    assert _version(world, quality, source).get("need_mbps") == float(need)


@then(parsers.parse('версія "{quality}" "{source}" не має потреби у швидкості'))
def version_without_need(world: World, quality: str, source: str) -> None:
    row = _version(world, quality, source)
    assert "need_mbps" in row
    assert row["need_mbps"] is None


@then(parsers.parse('версія "{quality}" "{source}" має причину "{reason}"'))
def version_reason(world: World, quality: str, source: str, reason: str) -> None:
    assert _version(world, quality, source)["reason"] == reason


@then(
    parsers.parse('версія "{quality}" "{source}" має стан довшої перевірки "{state}"')
)
def version_long_check(world: World, quality: str, source: str, state: str) -> None:
    assert _version(world, quality, source).get("long_check") == state


@then(
    parsers.parse(
        'у пошуку "{query}" версія "{quality}" "{source}" має стан довшої перевірки "{state}"'
    )
)
def search_version_long_check(
    world: World, query: str, quality: str, source: str, state: str
) -> None:
    assert world.row(query, quality, source).get("long_check") == state


@when(parsers.parse('людина тисне «Перевірити довше» в рядку "{quality}" "{source}"'))
def press_long_check(world: World, quality: str, source: str) -> None:
    number = _number(world, quality, source)
    world.pressed_at = world.clock.now()
    world.response = world.client.post(
        f"{BOARD_PATH}/{world.ids[_last(world)]}/rows/{number}/check"
    )


@when(parsers.parse("людина просить довшу перевірку рядка з номером {number:d}"))
def press_long_check_number(world: World, number: int) -> None:
    world.response = world.client.post(
        f"{BOARD_PATH}/{world.ids[_last(world)]}/rows/{number}/check"
    )


@then(parsers.parse('в черзі одна задача "{kind}" для цього пошуку'))
def one_job_of_search(world: World, kind: str) -> None:
    jobs = _queued(world, kind)
    assert len(jobs) == 1, jobs
    assert jobs[0]["search_id"] == world.ids[_last(world)]


@then(parsers.parse("довша перевірка тривала від {low:d} до {high:d} с"))
def long_check_took(world: World, low: int, high: int) -> None:
    assert world.pressed_at is not None, "довшу перевірку не просили"
    took = (world.clock.now() - world.pressed_at).total_seconds()
    assert low <= took <= high, took


@then("у TorrServer нема тимчасових торентів")
def no_temporary_torrents(world: World) -> None:
    assert world.streamer.torrents == {}


@when("воркер зупиняється посеред довшої перевірки")
def worker_stops_mid_check(world: World) -> None:
    """Як зупинка служби: задача перервана на заміру швидкості й повернута в чергу."""

    async def interrupted() -> None:
        raise asyncio.CancelledError

    world.streamer.on_speed = interrupted
    handlers = job_handlers(world.container)

    async def work() -> None:
        queue = world.queue(SEARCH_CHECK_JOB)
        job = await queue.claim("test")
        assert job is not None, "довшої перевірки в черзі нема"
        try:
            await handlers[job.kind](job.payload)
        except asyncio.CancelledError:
            await queue.requeue(job.id, attempt=job.attempts)
        else:
            raise AssertionError("перевірка мала бути перервана")

    try:
        world.client.portal.call(work)  # type: ignore[union-attr]
    finally:
        world.streamer.on_speed = None


@then(parsers.re(r"версії пошуку \"(?P<query>[^\"]+)\" за порядком: (?P<items>.+)$"))
def versions_in_order(world: World, query: str, items: str) -> None:
    expected = re.findall(r'"([^"]+)" "([^"]+)"', items)
    actual = [(v["quality"], v["source"]) for v in world.get(query)["versions"]]
    assert actual == expected


@then(
    parsers.parse(
        'у відповіді пошуку "{query}" версії без груп, а групи лишаються: "{heading}"'
    )
)
def versions_without_groups(world: World, query: str, heading: str) -> None:
    body = world.get(query)
    assert [v["quality"] for v in body["versions"]] == ["1080p"]
    assert all("rows" not in v and "heading" not in v for v in body["versions"])
    assert [g["heading"] for g in body["groups"]] == [heading]


@then(
    parsers.re(r"мови версій пошуку \"(?P<query>[^\"]+)\" за порядком: (?P<items>.+)$")
)
def version_languages_in_order(world: World, query: str, items: str) -> None:
    expected = re.findall(r'"([^"]*)"', items)
    actual = [" ".join(v["languages"]) for v in world.get(query)["versions"]]
    assert actual == expected


def _advice(world: World, query: str) -> dict[str, Any] | None:
    advice: dict[str, Any] | None = world.get(query)["recommendation"]
    return advice


def _stored_row(world: World, query: str, n: int) -> SearchRow:
    """Рядок видачі за номером `n`: версії, яких не можна додати, у списку `versions` не йдуть."""

    async def read() -> SearchRow:
        async with world.container.unit_of_work() as tx:
            record = await tx.searches.get(UUID(world.ids[query]))
        assert record is not None
        return record.rows[n - 1]

    return world.client.portal.call(read)  # type: ignore[union-attr,no-any-return]


@then(
    parsers.parse(
        'рекомендація пошуку "{query}": "{quality}" "{source}", дія "{action}", причина "{code}"'
    )
)
def recommendation_is(
    world: World, query: str, quality: str, source: str, action: str, code: str
) -> None:
    advice = _advice(world, query)
    assert advice is not None, world.get(query)["message"]
    version = next(v for v in world.get(query)["versions"] if v["n"] == advice["n"])
    assert (version["quality"], version["source"]) == (quality, source)
    assert (advice["action"], advice["reason_code"]) == (action, code)
    assert advice["reason"]


def _better(
    world: World, query: str, quality: str, source: str, code: str
) -> dict[str, Any]:
    advice = _advice(world, query)
    assert advice is not None, world.get(query)["message"]
    better = advice["better"]
    assert better is not None, advice
    row = _stored_row(world, query, better["n"])
    assert (replies.screen_text(row), replies.SOURCE[row.source]) == (quality, source)
    assert better["reason_code"] == code
    assert better["reason"]
    result: dict[str, Any] = better
    return result


@then(
    parsers.parse(
        'краща версія пошуку "{query}": "{quality}" "{source}", причина "{code}", бракує {gb:d} ГБ'
    )
)
def better_is_short_of_space(
    world: World, query: str, quality: str, source: str, code: str, gb: int
) -> None:
    better = _better(world, query, quality, source, code)
    assert better["missing_bytes"] == gb * GB


@then(
    parsers.parse(
        'краща версія пошуку "{query}": "{quality}" "{source}", причина "{code}", без розміру'
    )
)
def better_without_size(
    world: World, query: str, quality: str, source: str, code: str
) -> None:
    assert _better(world, query, quality, source, code)["missing_bytes"] is None


@then(parsers.parse('у рекомендації пошуку "{query}" нема кращої версії'))
def no_better(world: World, query: str) -> None:
    advice = _advice(world, query)
    assert advice is not None, world.get(query)["message"]
    assert advice["better"] is None


@then(parsers.parse('у пошуку "{query}" нема рекомендації, а повідомлення: "{text}"'))
def no_recommendation(world: World, query: str, text: str) -> None:
    body = world.get(query)
    assert body["recommendation"] is None
    assert body["message"] == text
