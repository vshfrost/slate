"""Кроки для features/legacy_streams*.feature: стріми в `python -m bootstrap.import_legacy`."""

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.board.title import BuildTitle, TitleCard
from application.board.wall import BuildWall
from application.works.poster import POSTER_JOB, FetchPoster, WorkPoster
from bootstrap.import_legacy import main
from infrastructure.clock import SystemClock
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.legacy_catalog import LegacyJellyfin
from tests.support.legacy_torrserver import GB, LegacyTorrServer, hash_of
from tests.support.posters import FakePosters
from tests.support.telegram import register_person
from tests.support.torrents import FakeDownloads, FakeStreamer

scenarios(
    "features/legacy_streams.feature",
    "features/legacy_streams_series.feature",
    "features/legacy_streams_failures.feature",
)

STREAM_BASE = "http://tv.test:8090"
JELLYFIN_URL = "http://jellyfin.test:8096"
_HEADER = (
    "| Дата | Хто додав | Фільм | Рік | Ресурс | Якість | Розмір | Сідери | Мова "
    "| Нотатка |\n"
    "|------|-----------|-------|-----|--------|--------|--------|--------|------"
    "|---------|\n"
)


@dataclass
class Outcome:
    code: int
    out: str
    err: str


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture(autouse=True)
def jellyfin(monkeypatch: pytest.MonkeyPatch) -> LegacyJellyfin:
    fake = LegacyJellyfin()
    fake.install(monkeypatch)
    return fake


@pytest.fixture(autouse=True)
def torrserver(
    monkeypatch: pytest.MonkeyPatch, jellyfin: LegacyJellyfin
) -> LegacyTorrServer:
    fake = LegacyTorrServer()
    fake.install(monkeypatch, JELLYFIN_URL)
    return fake


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """Тека імпорту з порожньою історією; записи додає крок `Дано`."""
    path = tmp_path / "legacy"
    path.mkdir()
    (path / "watched.md").write_text(_HEADER, encoding="utf-8")
    return path


@pytest.fixture
def library(tmp_path: Path) -> Path:
    path = tmp_path / "strm"
    path.mkdir()
    return path


@pytest.fixture
def posters() -> FakePosters:
    return FakePosters()


@pytest.fixture(autouse=True)
def _no_long_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Мертва роздача в тесті чекається частки секунди, а не хвилину."""
    monkeypatch.setattr("application.legacy.streams.REVIVE_SECONDS", 0.05)


@pytest.fixture(autouse=True)
def _environment(
    monkeypatch: pytest.MonkeyPatch, database_url: str, library: Path
) -> None:
    env = {
        "DATABASE_URL": database_url,
        "CHAT_CHANNEL": "telegram",
        "TELEGRAM_BOT_TOKEN": "123456:bot-token-for-bdd",
        "TELEGRAM_CHAT_ID": "-1001234567890",
        "TIMEZONE": "Europe/Kyiv",
        "STRM_DIR": str(library),
        "STREAM_BASE_URL": STREAM_BASE,
    }
    for name, value in env.items():
        monkeypatch.setenv(f"SLATE_{name}", value)


def rows(portal: BlockingPortal, engine: AsyncEngine, sql: str) -> list[Any]:
    async def fetch() -> list[Any]:
        async with engine.connect() as conn:
            return list(await conn.execute(text(sql)))

    return portal.call(fetch)


@given(parsers.parse('користувач чату "{name}"'))
def person(portal: BlockingPortal, engine: AsyncEngine, name: str) -> None:
    register_person(
        portal, engine, "1001", "00000000-0000-0000-0000-0000000000aa", name
    )


@given(
    parsers.parse(
        'каталог знає фільм "{title}" з id {tmdb:d}, українською "{ua}", {year:d} року'
    )
)
def knows_film(
    jellyfin: LegacyJellyfin, title: str, tmdb: int, ua: str, year: int
) -> None:
    jellyfin.add(title, "movie", tmdb, year, ua)


@given("в історії старого агента фільми:")
def history(folder: Path, datatable: list[list[str]]) -> None:
    names = datatable[0]
    lines = []
    for cells in datatable[1:]:
        row = dict(zip(names, cells, strict=True))
        lines.append(
            f"| {row['дата']} | ivan | {row['фільм']} | {row['рік']} | Toloka "
            f"| 2160p | {row['розмір']} | 10 | UA | {row.get('нотатка', '—')} |\n"
        )
    (folder / "watched.md").write_text(_HEADER + "".join(lines), encoding="utf-8")


@given(
    parsers.re(
        r'у старому TorrServer торент "(?P<alias>\w)" "(?P<title>[^"]*)", '
        r"(?P<size>[\d.]+) ГБ, доданий (?P<added>[\d-]+)"
        r'(?:, афіша "(?P<poster>[^"]*)")?'
    )
)
def old_torrent(
    torrserver: LegacyTorrServer,
    alias: str,
    title: str,
    size: str,
    added: str,
    poster: str | None,
) -> None:
    torrserver.add(alias, title, float(size), added, poster or "")


@given(parsers.parse('у торента "{alias}" переглянуто файл {file_id:d}'))
def marked(torrserver: LegacyTorrServer, alias: str, file_id: int) -> None:
    torrserver.marks[hash_of(alias)] = {file_id}


def _put_strm(library: Path, path: str, alias: str) -> None:
    target = library / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        f"{STREAM_BASE}/stream?link={hash_of(alias)}&index=1&play", encoding="utf-8"
    )


@given(parsers.parse('є .strm "{path}" на торент "{alias}"'))
def existing_strm(library: Path, path: str, alias: str) -> None:
    _put_strm(library, path, alias)


@given("теку .strm не задано")
def no_library(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SLATE_STRM_DIR")


@dataclass
class Owners:
    changed: list[tuple[Path, int, int]]


@given("перенесення запускає root", target_fixture="owners")
def as_root(monkeypatch: pytest.MonkeyPatch) -> Owners:
    owners = Owners([])

    def chown(path: Any, user: Any = None, group: Any = None) -> None:
        owners.changed.append((Path(path), user, group))

    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(shutil, "chown", chown)
    return owners


@when("запускаємо перенесення стрімів", target_fixture="outcome")
def transferred(capsys: pytest.CaptureFixture[str], folder: Path) -> Outcome:
    capsys.readouterr()
    code = main([str(folder)])
    captured = capsys.readouterr()
    return Outcome(code, captured.out, captured.err)


@when("воркер завантажує постери")
def runs_posters(
    portal: BlockingPortal,
    engine: AsyncEngine,
    uow: UnitOfWorkFactory,
    posters: FakePosters,
) -> None:
    queue = PostgresJobQueue(engine, SystemClock())
    fetch = FetchPoster(uow=uow, posters=posters)

    async def run_all() -> None:
        while (job := await queue.claim("test")) is not None:
            if job.kind == POSTER_JOB:
                await fetch.execute(job.payload)
            await queue.complete(job.id, attempt=job.attempts)

    portal.call(run_all)


@then("перенесення успішне")
def succeeded(outcome: Outcome) -> None:
    assert outcome.code == 0, outcome.err


@then(parsers.parse('у звіті є "{line}"'))
def reported(outcome: Outcome, line: str) -> None:
    assert line in outcome.out


@then(parsers.parse('є .strm "{path}" на торент "{alias}", файл {file_id:d}'))
def strm_is(library: Path, path: str, alias: str, file_id: int) -> None:
    target = library / path
    assert target.is_file(), sorted(str(p) for p in library.rglob("*.strm"))
    assert target.read_text(encoding="utf-8") == (
        f"{STREAM_BASE}/stream?link={hash_of(alias)}&index={file_id}&play"
    )


@then("Jellyfin перечитав бібліотеки")
def refreshed(torrserver: LegacyTorrServer) -> None:
    assert torrserver.refreshes == 1


@then(parsers.parse("в історії записів: {count:d}"))
def history_count(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    [found] = rows(portal, engine, "SELECT count(*) AS n FROM views")
    assert found.n == count


def _hash_on(portal: BlockingPortal, engine: AsyncEngine, day: str) -> list[str]:
    found = rows(portal, engine, "SELECT info_hash, watched_at FROM views")
    zone = ZoneInfo("Europe/Kyiv")
    return [
        row.info_hash
        for row in found
        if row.watched_at.astimezone(zone).date().isoformat() == day
    ]


@then(parsers.parse('запис історії за {day} має hash торента "{alias}"'))
def record_has_hash(
    portal: BlockingPortal, engine: AsyncEngine, day: str, alias: str
) -> None:
    assert _hash_on(portal, engine, day) == [hash_of(alias)]


@then(parsers.parse("запис історії за {day} без hash"))
def record_has_no_hash(portal: BlockingPortal, engine: AsyncEngine, day: str) -> None:
    assert _hash_on(portal, engine, day) == [""]


def _wall(uow: UnitOfWorkFactory, torrserver: LegacyTorrServer) -> BuildWall:
    streamer = FakeStreamer(FakeClock())
    streamer.torrents = {t.hash: t.title for t in torrserver.torrents}
    return BuildWall(uow=uow, streamer=streamer, downloads=FakeDownloads())


def _card(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    torrserver: LegacyTorrServer,
    title: str,
) -> TitleCard:
    wall = _wall(uow, torrserver)

    async def build() -> TitleCard:
        page = await wall.execute(offset=0, limit=100)
        found = [item for item in page.items if item.title == title]
        assert len(found) == 1, [item.title for item in page.items]
        return await BuildTitle(uow=uow, wall=wall).execute(found[0].id)

    return portal.call(build)


@then(
    parsers.parse('у картці "{title}" роздача з hash торента "{alias}" на телевізорі')
)
def card_streams(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    torrserver: LegacyTorrServer,
    title: str,
    alias: str,
) -> None:
    card = _card(portal, uow, torrserver, title)
    assert [(r.hash, r.streaming) for r in card.releases] == [(hash_of(alias), True)]


@then(parsers.parse('тайтл "{title}" на стіні має копію постера "{url}"'))
def wall_poster(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    torrserver: LegacyTorrServer,
    title: str,
    url: str,
) -> None:
    card = _card(portal, uow, torrserver, title)
    assert card.poster is not None
    assert card.poster.startswith("/works/")
    work_id = card.poster.split("/")[2]
    copy = portal.call(lambda: WorkPoster(uow=uow).execute(UUID(work_id)))
    assert copy == f"image:{url}".encode()


@then(parsers.parse('нотатка картки тайтла "{title}" — "{note}"'))
def card_note(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    torrserver: LegacyTorrServer,
    title: str,
    note: str,
) -> None:
    assert _card(portal, uow, torrserver, title).note.text == note


@then("TorrServer отримував лише список і файли")
def only_read(torrserver: LegacyTorrServer) -> None:
    assert set(torrserver.calls) == {"list", "files"}, torrserver.calls


@then(parsers.parse('у торента "{alias}" досі переглянуто файл {file_id:d}'))
def still_marked(torrserver: LegacyTorrServer, alias: str, file_id: int) -> None:
    assert torrserver.marks[hash_of(alias)] == {file_id}


@then(parsers.parse('власникові теки .strm віддано "{first}", "{second}" і "{third}"'))
def handed_over(
    owners: Owners, library: Path, first: str, second: str, third: str
) -> None:
    root = library.stat()
    given_away = {
        path.relative_to(library).as_posix()
        for path, user, group in owners.changed
        if (user, group) == (root.st_uid, root.st_gid)
    }
    assert {first, second, third} <= given_away, owners.changed


# --- Серіали (features/legacy_streams_series.feature) ---


@given(
    parsers.parse(
        'каталог знає серіал "{title}" з id {tmdb:d}, українською "{ua}", {year:d} року'
    )
)
def knows_series(
    jellyfin: LegacyJellyfin, title: str, tmdb: int, ua: str, year: int
) -> None:
    jellyfin.add(title, "tv", tmdb, year, ua)


@given(
    parsers.parse(
        'стеження старого агента за торентом "{alias}" "{title}", серій {have:d} з {total:d}'
    )
)
def old_watch(folder: Path, alias: str, title: str, have: int, total: int) -> None:
    entry = {
        "hash": hash_of(alias),
        "title": title,
        "download_url": "http://prowlarr.example/1/download?link=abc",
        "have": have,
        "total": total,
        "added": "2026-03-01",
    }
    (folder / "series_watch.json").write_text(json.dumps([entry]), encoding="utf-8")


@given(parsers.parse('торент "{alias}" має файли:'))
def torrent_files(
    torrserver: LegacyTorrServer, alias: str, datatable: list[list[str]]
) -> None:
    torrserver.files[hash_of(alias)] = [
        {"id": int(file_id), "path": path, "length": 2 * GB}
        for file_id, path in datatable[1:]
    ]


@given("перенесення стрімів уже запускали")
def transferred_before(capsys: pytest.CaptureFixture[str], folder: Path) -> None:
    first = transferred(capsys, folder)
    assert first.code == 0, first.err


def _sql(portal: BlockingPortal, engine: AsyncEngine, statement: str) -> None:
    async def run() -> None:
        async with engine.begin() as conn:
            await conn.execute(text(statement))

    portal.call(run)


@given(parsers.parse('у slate прибрали стрім і стеження торента "{alias}"'))
def removed_in_slate(
    portal: BlockingPortal,
    engine: AsyncEngine,
    torrserver: LegacyTorrServer,
    library: Path,
    alias: str,
) -> None:
    for path in library.rglob("*.strm"):
        if hash_of(alias) in path.read_text(encoding="utf-8"):
            path.unlink()
    torrserver.torrents = [t for t in torrserver.torrents if t.hash != hash_of(alias)]
    _sql(portal, engine, "DELETE FROM series_watches")


@then(
    parsers.parse(
        'увімкнене стеження за торентом "{alias}": тека "{name}" {year:d} року, '
        "сезон {season:d}, серій {have:d} з {total:d}"
    )
)
def watched_series(
    portal: BlockingPortal,
    engine: AsyncEngine,
    alias: str,
    name: str,
    year: int,
    season: int,
    have: int,
    total: int,
) -> None:
    [row] = rows(portal, engine, "SELECT * FROM series_watches")
    assert (row.info_hash, row.enabled) == (hash_of(alias), True)
    assert (row.name, row.year, row.season) == (name, year, season)
    assert (row.have, row.total) == (have, total)


@then(parsers.parse("запис історії за {day} — серіал, сезон {season:d}"))
def record_is_series(
    portal: BlockingPortal, engine: AsyncEngine, day: str, season: int
) -> None:
    zone = ZoneInfo("Europe/Kyiv")
    found = [
        (row.series, row.season)
        for row in rows(portal, engine, "SELECT series, season, watched_at FROM views")
        if row.watched_at.astimezone(zone).date().isoformat() == day
    ]
    assert found == [(True, season)]


@then(parsers.parse('запис історії називається "{title}"'))
def record_is_titled(portal: BlockingPortal, engine: AsyncEngine, title: str) -> None:
    [row] = rows(portal, engine, "SELECT title, original_title FROM views")
    assert (row.title, row.original_title) == (title, title)


@then(parsers.parse("стежень за серіалами: {count:d}"))
def watches_count(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    [found] = rows(portal, engine, "SELECT count(*) AS n FROM series_watches")
    assert found.n == count


@then("у бібліотеці нема .strm")
def no_strm(library: Path) -> None:
    assert list(library.rglob("*.strm")) == []


# --- Збої й повтор (features/legacy_streams_failures.feature) ---


@given(parsers.parse('TorrServer не віддає файлів торента "{alias}"'))
def dead(torrserver: LegacyTorrServer, alias: str) -> None:
    torrserver.dead.add(hash_of(alias))


@given("TorrServer не відповідає")
def down(torrserver: LegacyTorrServer) -> None:
    torrserver.down = True


@given("TorrServer перестає відповідати після першого списку файлів")
def dies(torrserver: LegacyTorrServer) -> None:
    torrserver.dies_after_files = 1


@when("TorrServer знову відповідає")
def up(torrserver: LegacyTorrServer) -> None:
    torrserver.down = False
    torrserver.dies_after_files = None


@given("теки .strm на диску нема")
def library_gone(library: Path) -> None:
    library.rmdir()


@given(".strm фільму прибрали в slate")
def strm_removed(library: Path) -> None:
    for path in library.rglob("*.strm"):
        path.unlink()


@given("Jellyfin не перечитує бібліотеки")
def refresh_fails(torrserver: LegacyTorrServer) -> None:
    torrserver.refresh_fails = True


@then(parsers.parse('перенесення не вдалося з повідомленням "{message}"'))
def failed(outcome: Outcome, message: str) -> None:
    assert outcome.code == 1, outcome.out
    assert message in outcome.err
