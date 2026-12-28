"""Кроки для features/legacy_import.feature: команда `python -m bootstrap.import_legacy`."""

import re
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import ValidationError
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.board.author import BoardAuthor
from application.board.note import TitleNotes
from application.board.title import BuildTitle, TitleCard
from application.board.wall import BuildWall
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.ports.played import Played
from application.ports.viewing import View
from application.settings.desk import SettingsDesk
from application.works.poster import POSTER_JOB, FetchPoster, WorkPoster
from bootstrap.import_legacy import main
from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.shared.errors import InvalidValue
from infrastructure.clock import SystemClock
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.legacy_catalog import LegacyJellyfin
from tests.support.posters import FakePosters
from tests.support.telegram import register_person
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of

scenarios(
    "features/legacy_import.feature",
    "features/legacy_import_errors.feature",
    "features/legacy_import_works.feature",
    "features/legacy_import_no_telegram.feature",
    "features/legacy_import_languages.feature",
    "features/legacy_import_reading.feature",
    "features/legacy_import_releases.feature",
    "features/legacy_import_notes.feature",
    "features/legacy_import_search.feature",
    "features/legacy_import_mapping.feature",
    "features/legacy_import_repeat.feature",
)

# Хто отримує старий лист очікування у сценаріях, де це не предмет перевірки.
OWNER = ["--waitlist-owner", "ivan"]
SAMPLES = Path(__file__).resolve().parents[1] / "support" / "legacy"
# Справжній формат `watched.md`: довільний текст перед таблицею, порожній рядок після заголовка.
HISTORY = SAMPLES.with_name("legacy_history")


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
    """Каталог назв — справжній адаптер Jellyfin, мережа — фейковий Jellyfin."""
    fake = LegacyJellyfin()
    fake.install(monkeypatch)
    return fake


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "legacy"


@pytest.fixture(autouse=True)
def _environment(monkeypatch: pytest.MonkeyPatch, database_url: str) -> None:
    env = {
        "DATABASE_URL": database_url,
        "CHAT_CHANNEL": "telegram",
        "TELEGRAM_BOT_TOKEN": "123456:bot-token-for-bdd",
        "TELEGRAM_CHAT_ID": "-1001234567890",
        "TIMEZONE": "Europe/Kyiv",
    }
    for name, value in env.items():
        monkeypatch.setenv(f"SLATE_{name}", value)


def run(
    capsys: pytest.CaptureFixture[str],
    arguments: Sequence[str],
) -> Outcome:
    capsys.readouterr()
    try:
        code = main(arguments)
    except SystemExit as exit_:  # argparse: невідомий параметр
        code = int(str(exit_.code))
    except ValidationError as error:
        raise AssertionError(f"налаштування відхилено: {error}") from None
    captured = capsys.readouterr()
    return Outcome(code, captured.out, captured.err)


def rows(portal: BlockingPortal, engine: AsyncEngine, sql: str) -> list[Any]:
    async def fetch() -> list[Any]:
        async with engine.connect() as conn:
            return list(await conn.execute(text(sql)))

    return portal.call(fetch)


@given(parsers.parse('користувачі чату "{first}" і "{second}"'))
def people(
    portal: BlockingPortal, uow: UnitOfWorkFactory, first: str, second: str
) -> None:
    entries = [
        ProvisionEntry(ChatUserId("1001"), Role.ADMIN),
        ProvisionEntry(ChatUserId("1002"), Role.USER),
    ]
    portal.call(ProvisionUsers(uow=uow, ids=SequentialIds()).execute, entries)
    _rename(portal, uow, "1001", first)
    _rename(portal, uow, "1002", second)


def _rename(
    portal: BlockingPortal, uow: UnitOfWorkFactory, chat_user_id: str, name: str
) -> None:
    async def rename() -> None:
        async with uow() as tx:
            user = await tx.users.find_by_chat_user_id(ChatUserId(chat_user_id))
            assert user is not None
            await tx.users.set_name(user.id, name)
            await tx.commit()

    portal.call(rename)


@given(parsers.parse('у чаті людину "{old}" звуть "{new}"'))
def renamed(portal: BlockingPortal, uow: UnitOfWorkFactory, old: str, new: str) -> None:
    _rename(portal, uow, {"ivan": "1001", "maria": "1002"}[old], new)


@given(parsers.parse('людина "{chat_id}" з імʼям "{name}" уже зареєстрована з чату'))
def registered(
    portal: BlockingPortal, engine: AsyncEngine, chat_id: str, name: str
) -> None:
    register_person(
        portal, engine, chat_id, "00000000-0000-0000-0000-0000000000aa", name
    )


@given("тека старого агента з прикладовими файлами")
def samples(folder: Path) -> None:
    shutil.copytree(SAMPLES, folder)


@given("тека старого агента з історією справжнього формату")
def real_history(folder: Path) -> None:
    shutil.copytree(HISTORY, folder)


@given(parsers.parse('у файлі "{name}" замінено "{old}" на "{new}"'))
def edited(folder: Path, name: str, old: str, new: str) -> None:
    path = folder / name
    content = path.read_text(encoding="utf-8")
    assert old in content
    path.write_text(content.replace(old, new), encoding="utf-8")


@given(parsers.parse('з теки прибрано файл "{name}"'))
def removed(folder: Path, name: str) -> None:
    (folder / name).unlink()


@given(parsers.parse('у базі мови пошуку "{codes}"'))
def languages_set(portal: BlockingPortal, uow: UnitOfWorkFactory, codes: str) -> None:
    desk = SettingsDesk(uow=uow, clock=SystemClock())

    async def run() -> None:
        try:
            await desk.change({"languages": codes.split()})
        except InvalidValue as refusal:
            raise AssertionError(f"мови не прийнято: {refusal.message}") from None

    portal.call(run)


@then(parsers.parse('в базі мови "{codes}"'))
def languages_are(portal: BlockingPortal, uow: UnitOfWorkFactory, codes: str) -> None:
    desk = SettingsDesk(uow=uow, clock=SystemClock())
    assert " ".join(portal.call(desk.current).languages) == codes


@given("перенесення вже запускали")
def imported_before(capsys: pytest.CaptureFixture[str], folder: Path) -> None:
    first = run(capsys, [str(folder), *OWNER])
    assert first.code == 0, first.err


@given("slate замінив роздачу серіалу на нову")
def series_swapped(portal: BlockingPortal, uow: UnitOfWorkFactory) -> None:
    async def swap() -> None:
        async with uow() as tx:
            [watch] = await tx.series.all()
            await tx.series.update(replace(watch, info_hash="2" * 40, have=6))
            await tx.commit()

    portal.call(swap)


@when("запускаємо перенесення", target_fixture="outcome")
def imported(capsys: pytest.CaptureFixture[str], folder: Path) -> Outcome:
    return run(capsys, [str(folder), *OWNER])


@when("запускаємо перенесення без власника листа", target_fixture="outcome")
def imported_without_owner(capsys: pytest.CaptureFixture[str], folder: Path) -> Outcome:
    return run(capsys, [str(folder)])


@when(
    parsers.parse('запускаємо перенесення з власником листа "{owner}"'),
    target_fixture="outcome",
)
def imported_for(
    capsys: pytest.CaptureFixture[str],
    folder: Path,
    owner: str,
) -> Outcome:
    return run(capsys, [str(folder), "--waitlist-owner", owner])


@when(
    parsers.parse('запускаємо перенесення з параметром "{flag}" "{value}"'),
    target_fixture="outcome",
)
def imported_with(
    capsys: pytest.CaptureFixture[str],
    folder: Path,
    flag: str,
    value: str,
) -> Outcome:
    return run(capsys, [str(folder), *OWNER, flag, value])


@then("перенесення успішне")
def succeeded(outcome: Outcome) -> None:
    assert outcome.code == 0, outcome.err


@then(parsers.parse('у звіті є "{line}"'))
def reported(outcome: Outcome, line: str) -> None:
    assert line in outcome.out


@then(
    parsers.parse(
        "в базі переглядів {views:d}, серіалів {series:d}, "
        "очікувань {waiting:d}, замірів {samples:d}"
    )
)
def counts(
    portal: BlockingPortal,
    engine: AsyncEngine,
    views: int,
    series: int,
    waiting: int,
    samples: int,
) -> None:
    [found] = rows(
        portal,
        engine,
        "SELECT (SELECT count(*) FROM views), (SELECT count(*) FROM series_watches),"
        " (SELECT count(*) FROM waitlist), (SELECT count(*) FROM speed_samples)",
    )
    assert tuple(found) == (views, series, waiting, samples)


@then(
    parsers.re(
        r'в історії є "(?P<title>[^"]*)" від "(?P<who>[^"]*)" за (?P<day>\S+), '
        r'якість "(?P<quality>[^"]*)", нотатка "(?P<note>[^"]*)"'
    )
)
def in_history(
    portal: BlockingPortal,
    engine: AsyncEngine,
    title: str,
    who: str,
    day: str,
    quality: str,
    note: str,
) -> None:
    found = {
        row.title: row
        for row in rows(
            portal,
            engine,
            "SELECT v.title, coalesce(t.name, '') AS who, v.quality, v.note, "
            "v.watched_at FROM views v "
            "LEFT JOIN telegram_users t ON t.user_id = v.user_id",
        )
    }
    assert title in found, sorted(found)
    entry = found[title]
    assert (entry.who, entry.quality, entry.note) == (who, quality, note)
    local = entry.watched_at.astimezone(ZoneInfo("Europe/Kyiv"))
    assert local.date() == date.fromisoformat(day)


@then(parsers.parse('скачаним позначено лише "{title}"'))
def downloaded(portal: BlockingPortal, engine: AsyncEngine, title: str) -> None:
    found = rows(portal, engine, "SELECT title FROM views WHERE downloaded")
    assert [row.title for row in found] == [title]


@then(
    parsers.parse(
        'серіал "{name}" {year:d} року, сезон {season:d}, серій {have:d} з {total:d}, '
        "чекає на оновлення за адресою топіка"
    )
)
def series_kept(
    portal: BlockingPortal,
    engine: AsyncEngine,
    name: str,
    year: int,
    season: int,
    have: int,
    total: int,
) -> None:
    [row] = rows(portal, engine, "SELECT * FROM series_watches")
    assert (row.name, row.year, row.season, row.have, row.total) == (
        name,
        year,
        season,
        have,
        total,
    )
    assert row.info_hash == "1" * 40
    assert row.torrent_url == "http://prowlarr.example/1/download?link=abc"
    assert row.release_title == ("Severance / Розрив (Сезон 2, серії 1-5 з 10) [2025]")


@then(
    parsers.parse(
        'в листі очікування фільм "{name}" з id каталогу {tmdb:d}, уже сповіщений'
    )
)
def movie_waits(
    portal: BlockingPortal, engine: AsyncEngine, name: str, tmdb: int
) -> None:
    [row] = rows(portal, engine, "SELECT * FROM waitlist WHERE kind = 'movie'")
    assert (row.ua, row.tmdb_id, row.season, row.year) == (name, tmdb, None, 2026)
    assert row.notified == [1, 2, 3]


@then(
    parsers.parse(
        'в листі очікування серіал "{name}" з id каталогу {tmdb:d}, сезон {season:d}, '
        "ще не сповіщений"
    )
)
def series_waits(
    portal: BlockingPortal, engine: AsyncEngine, name: str, tmdb: int, season: int
) -> None:
    [row] = rows(portal, engine, "SELECT * FROM waitlist WHERE kind = 'tv'")
    assert (row.ua, row.tmdb_id, row.season, row.notified) == (name, tmdb, season, None)


@then(
    parsers.parse(
        'серед замірів "{tracker}" {mbps:g} Мбіт/с при {seeders:d} сідах '
        "і {leechers:d} лічерах"
    )
)
def sample_kept(
    portal: BlockingPortal,
    engine: AsyncEngine,
    tracker: str,
    mbps: float,
    seeders: int,
    leechers: int,
) -> None:
    found = rows(
        portal,
        engine,
        "SELECT tracker, mbps, seeders, leechers FROM speed_samples ORDER BY mbps DESC",
    )
    assert tuple(found[0]) == (tracker, mbps, seeders, leechers)


@given(parsers.parse('файл "{name}" має вміст "{content}"'))
def content_is(folder: Path, name: str, content: str) -> None:
    (folder / name).write_text(content, encoding="utf-8")


@given("Jellyfin не відповідає")
def jellyfin_down(jellyfin: LegacyJellyfin) -> None:
    jellyfin.down = True


@then(parsers.parse('перенесення не вдалося з повідомленням "{message}"'))
def failed(outcome: Outcome, message: str) -> None:
    assert outcome.code == 1
    assert message in outcome.err


@then(parsers.parse('усі {count:d} очікування в листі додані людиною "{chat_id}"'))
def waiting_owner(
    portal: BlockingPortal, engine: AsyncEngine, count: int, chat_id: str
) -> None:
    found = rows(
        portal,
        engine,
        "SELECT u.chat_user_id FROM waitlist w LEFT JOIN telegram_users u "
        "ON u.user_id::text = to_jsonb(w) ->> 'user_id'",
    )
    assert [row.chat_user_id for row in found] == [chat_id] * count


@when(
    parsers.parse(
        'запускаємо перенесення з власником листа "{owner}" і параметром "{flag}" "{value}"'
    ),
    target_fixture="outcome",
)
def imported_for_mapped(
    capsys: pytest.CaptureFixture[str],
    folder: Path,
    owner: str,
    flag: str,
    value: str,
) -> Outcome:
    arguments = [str(folder), "--waitlist-owner", owner, flag, value]
    return run(capsys, arguments)


@given("Telegram не підключено")
def no_telegram(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "CHAT_CHANNEL",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
    ):
        monkeypatch.delenv(f"SLATE_{name}", raising=False)


@given(parsers.parse('admin "{name}" з id "{chat_id}"'))
def admin_exists(
    portal: BlockingPortal, uow: UnitOfWorkFactory, name: str, chat_id: str
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_id), Role.ADMIN)
    portal.call(ProvisionUsers(uow=uow, ids=SequentialIds()).execute, [entry])
    _rename(portal, uow, chat_id, name)


@given("перенесення вже запускали без власника листа")
def imported_before_without_owner(
    capsys: pytest.CaptureFixture[str], folder: Path
) -> None:
    first = run(capsys, [str(folder)])
    assert first.code == 0, first.err


def _board_author(portal: BlockingPortal, uow: UnitOfWorkFactory) -> Any:
    author = BoardAuthor(uow=uow, ids=SequentialIds(start=900))
    return portal.call(author.resolve)


@then(parsers.parse('автор дій з борди — "{name}"'))
def board_author_is(
    portal: BlockingPortal, engine: AsyncEngine, uow: UnitOfWorkFactory, name: str
) -> None:
    author = _board_author(portal, uow)
    names = {
        str(row.user_id): row.name
        for row in rows(portal, engine, "SELECT user_id, name FROM telegram_users")
    }
    assert names[str(author.id.value)] == name


@then("всі записи історії й листа очікування належать автору дій з борди")
def owned_by_board_author(
    portal: BlockingPortal, engine: AsyncEngine, uow: UnitOfWorkFactory
) -> None:
    author = _board_author(portal, uow)
    for sql in ("SELECT user_id FROM views", "SELECT user_id FROM waitlist"):
        owners = {row.user_id for row in rows(portal, engine, sql)}
        assert owners == {author.id.value}, sql


# --- Старі записи отримують твір і постер (features/legacy_import_works.feature) ---


@given(
    parsers.parse(
        'Jellyfin знає фільм "{title}" з id {tmdb:d}, українською "{ua}", '
        '{year:d} року, постер "{poster}"'
    )
)
def jellyfin_knows(
    jellyfin: LegacyJellyfin, title: str, tmdb: int, ua: str, year: int, poster: str
) -> None:
    jellyfin.add(title, "movie", tmdb, year, ua, poster)


@given(parsers.parse('у базі є додавання "{title}" без твору'))
def view_without_work(
    portal: BlockingPortal, uow: UnitOfWorkFactory, title: str
) -> None:
    async def add() -> None:
        async with uow() as tx:
            await tx.viewing.add_view(
                View(
                    id=uuid4(),
                    user_id=UserId(uuid4()),
                    title=title,
                    quality="1080p",
                    tracker="Toloka",
                    info_hash="",
                    watched_at=datetime(2026, 4, 1, tzinfo=UTC),
                )
            )
            await tx.commit()

    portal.call(add)


@given(
    parsers.parse(
        'у базі є запис «переглянуто» фільм "{title}" {year:d} року без твору'
    )
)
def played_without_work(
    portal: BlockingPortal, uow: UnitOfWorkFactory, title: str, year: int
) -> None:
    async def add() -> None:
        async with uow() as tx:
            await tx.played.add(
                Played(
                    id=uuid4(),
                    key=f"movie:{title}:{year}",
                    kind="movie",
                    title=title,
                    year=year,
                    season=None,
                    last_episode=None,
                    played_at=datetime(2026, 4, 2, tzinfo=UTC),
                )
            )
            await tx.commit()

    portal.call(add)


@given("Jellyfin знову відповідає")
@when("Jellyfin знову відповідає")
def jellyfin_up(jellyfin: LegacyJellyfin) -> None:
    jellyfin.down = False


@when("запускаємо імпорт без старих файлів", target_fixture="outcome")
def imported_without_files(capsys: pytest.CaptureFixture[str]) -> Outcome:
    return run(capsys, [])


@given("воркер виконує задачі постерів")
@when("воркер виконує задачі постерів")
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


@pytest.fixture
def posters() -> FakePosters:
    return FakePosters()


def _work_of(
    portal: BlockingPortal, engine: AsyncEngine, table: str, column: str, value: str
) -> Any:
    [found] = rows(
        portal,
        engine,
        f"SELECT r.work_id, w.tmdb_id FROM {table} r "  # noqa: S608 - значення з тексту сценарію
        f"LEFT JOIN works w ON w.id = r.work_id WHERE r.{column} = '{value}'",
    )
    return found


@then(parsers.parse('запис історії "{title}" належить твору з id {tmdb:d}'))
def view_has_work(
    portal: BlockingPortal, engine: AsyncEngine, title: str, tmdb: int
) -> None:
    assert _work_of(portal, engine, "views", "title", title).tmdb_id == tmdb


@then(parsers.parse('запис історії "{title}" без твору'))
def view_has_no_work(portal: BlockingPortal, engine: AsyncEngine, title: str) -> None:
    assert _work_of(portal, engine, "views", "title", title).work_id is None


@then(parsers.parse('запис «переглянуто» "{title}" належить твору з id {tmdb:d}'))
def played_has_work(
    portal: BlockingPortal, engine: AsyncEngine, title: str, tmdb: int
) -> None:
    assert _work_of(portal, engine, "played", "title", title).tmdb_id == tmdb


@then(parsers.parse("в журналі творів {count:d}"))
def works_count(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    [found] = rows(portal, engine, "SELECT count(*) AS n FROM works")
    assert found.n == count


@then(parsers.parse("slate віддає копію постера твору з id {tmdb:d}"))
def serves_copy(
    portal: BlockingPortal, engine: AsyncEngine, uow: UnitOfWorkFactory, tmdb: int
) -> None:
    [found] = rows(
        portal,
        engine,
        f"SELECT id, poster_url FROM works WHERE tmdb_id = {tmdb}",  # noqa: S608
    )
    full = portal.call(lambda: WorkPoster(uow=uow).execute(found.id))
    small = portal.call(lambda: WorkPoster(uow=uow).execute(found.id, small=True))
    assert full == f"image:{found.poster_url}".encode()
    assert small is not None


@then("задач постера в черзі немає")
def no_poster_jobs(portal: BlockingPortal, engine: AsyncEngine) -> None:
    [found] = rows(
        portal,
        engine,
        f"SELECT count(*) AS n FROM jobs WHERE kind = '{POSTER_JOB}' AND state = 'queued'",  # noqa: S608
    )
    assert found.n == 0


# --- Старі роздачі в картці тайтла (features/legacy_import_releases.feature) ---

_HISTORY_HEADER = (
    "| Дата | Хто додав | Фільм | Рік | Ресурс | Якість | Розмір | Сідери | Мова "
    "| Нотатка |\n"
    "|------|-----------|-------|-----|--------|--------|--------|--------|------"
    "|---------|\n"
)


@pytest.fixture
def streamer(clock: FakeClock) -> FakeStreamer:
    return FakeStreamer(clock)


@given("в історії старого агента записи:")
def history_rows(folder: Path, datatable: list[list[str]]) -> None:
    names = datatable[0]
    lines = []
    for cells in datatable[1:]:
        row = dict(zip(names, cells, strict=True))
        lines.append(
            f"| {row['дата']} | ivan | {row['фільм']} | {row.get('рік', '—')} "
            f"| {row['ресурс']} "
            f"| {row['якість']} | {row['розмір']} | {row['сідери']} "
            f"| {row['мова']} | {row['нотатка']} |\n"
        )
    folder.mkdir(exist_ok=True)
    (folder / "watched.md").write_text(
        _HISTORY_HEADER + "".join(lines), encoding="utf-8"
    )


def _wall(uow: UnitOfWorkFactory, streamer: FakeStreamer) -> BuildWall:
    return BuildWall(uow=uow, streamer=streamer, downloads=FakeDownloads())


def _card(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
) -> TitleCard:
    wall = _wall(uow, streamer)

    async def build() -> TitleCard:
        page = await wall.execute(offset=0, limit=100)
        found = [item for item in page.items if item.title == title]
        assert len(found) == 1, [item.title for item in page.items]
        return await BuildTitle(uow=uow, wall=wall).execute(found[0].id)

    return portal.call(build)


def _unknown[T](cell: str, value: Callable[[str], T]) -> T | None:
    return None if cell == "—" else value(cell)


@then(parsers.parse('у картці "{title}" роздачі:'))
def card_releases(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
    datatable: list[list[str]],
) -> None:
    card = _card(portal, uow, streamer, title)
    names = datatable[0]
    expected = []
    for cells in datatable[1:]:
        row = dict(zip(names, cells, strict=True))
        expected.append(
            (
                row["назва роздачі"],
                _unknown(row["байт"], int),
                _unknown(row["сіди"], int),
                _unknown(row["мови"], str.split),
            )
        )
    found = [
        (r.release_name, r.size, r.seeders, r.audio_languages) for r in card.releases
    ]
    assert sorted(found, key=repr) == sorted(expected, key=repr)
    for release in card.releases:
        # Мови видно й серед доріжок, а чого файл не каже, те лишається невідомим.
        tracks = None if release.audio is None else [t.language for t in release.audio]
        assert tracks == release.audio_languages
        assert (release.video, release.subtitles, release.duration) == (None,) * 3


@then(parsers.parse('в історії картки "{title}" додавань: {count:d}'))
def card_history(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
    count: int,
) -> None:
    assert len(_card(portal, uow, streamer, title).history) == count


@then(
    parsers.parse(
        'у картці "{title}" {count:d} роздачі без hash, і жодну не переглянути'
    )
)
def card_without_hashes(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
    count: int,
) -> None:
    card = _card(portal, uow, streamer, title)
    assert [r.hash for r in card.releases] == [""] * count
    ids = {r.id for r in card.releases}
    assert len(ids) == count
    assert "" not in ids
    # Адреса роздачі в картці не схожа на hash торента.
    assert not any(re.fullmatch("[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", i) for i in ids)
    assert not card.item.available
    for release in card.releases:
        assert (release.streaming, release.kept, release.download) == (
            False,
            False,
            None,
        )


@given(parsers.parse('у TorrServer є торент "{name}" поза журналом'))
def outside_torrent(streamer: FakeStreamer, name: str) -> None:
    streamer.torrents[info_hash_of(name)] = name


@then(parsers.parse('першою в картці "{title}" стоїть роздача торента "{name}"'))
def first_release(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
    name: str,
) -> None:
    card = _card(portal, uow, streamer, title)
    assert [r.hash for r in card.releases] == [info_hash_of(name), ""]


@then(parsers.parse('в запису історії "{title}" є твір з id {tmdb:d}'))
def legacy_view_work(
    portal: BlockingPortal, engine: AsyncEngine, title: str, tmdb: int
) -> None:
    found = rows(
        portal,
        engine,
        "SELECT w.tmdb_id FROM views v JOIN works w ON w.id = v.work_id "  # noqa: S608 - значення з тексту сценарію
        f"WHERE v.title = '{title}'",
    )
    assert {row.tmdb_id for row in found} == {tmdb}


@then(parsers.parse("жодна стара роздача твору {tmdb:d} не є версією на телевізорі"))
def not_on_screen(portal: BlockingPortal, uow: UnitOfWorkFactory, tmdb: int) -> None:
    async def check() -> None:
        async with uow() as tx:
            [work] = [w for w in await tx.wall.works() if w.tmdb_id == tmdb]
            assert await tx.viewing.versions_of_work(work.id) == []
            assert (
                await tx.viewing.active_stream_hashes(work_id=work.id, season=None)
                == set()
            )
            later = datetime(2027, 1, 1, tzinfo=UTC)
            assert (
                await tx.viewing.version_at(work_id=work.id, season=None, at=later)
                is None
            )

    portal.call(check)


# --- Нотатки й повторний запуск (features/legacy_import_notes.feature) ---


@then(parsers.re(r'нотатка картки "(?P<title>[^"]*)" — "(?P<note>[^"]*)"'))
def card_note(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
    note: str,
) -> None:
    assert _card(portal, uow, streamer, title).note.text == note


@then(
    parsers.parse('нотатка картки "{title}" з абзаців "{first}" і "{second}"'),
)
def card_note_paragraphs(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
    first: str,
    second: str,
) -> None:
    assert _card(portal, uow, streamer, title).note.text == f"{first}\n\n{second}"


@given(parsers.parse('у тайтла "{title}" в slate є нотатка "{note}"'))
def slate_note(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
    note: str,
) -> None:
    card = _card(portal, uow, streamer, title)
    notes = TitleNotes(uow=uow, wall=_wall(uow, streamer))
    portal.call(notes.save, card.item.id, note, 0)


# Запис, який імпорт до появи даних роздачі зробив з рядка сценарію: id виведений з незмінних колонок рядка.
_OLD_ROW_ID = "9e23a8dc-b279-5aef-89c5-8abeefc2c4fb"


@given("в базі є запис, який попередній імпорт переніс без даних роздачі")
def old_import_row(portal: BlockingPortal, uow: UnitOfWorkFactory) -> None:
    async def add() -> None:
        async with uow() as tx:
            user = await tx.users.find_by_chat_user_id(ChatUserId("1001"))
            assert user is not None
            await tx.viewing.add_view(
                View(
                    id=UUID(_OLD_ROW_ID),
                    user_id=user.id,
                    title="Тихий Берег / Quiet Shore (2011) BDRip 1080p Ukr/Eng",
                    quality="1080p BDRIP",
                    tracker="Toloka.to",
                    info_hash="",
                    watched_at=datetime(2026, 1, 2, tzinfo=ZoneInfo("Europe/Kyiv")),
                    note="добрий фільм",
                )
            )
            await tx.commit()

    portal.call(add)


@then(parsers.parse('картка "{title}" не позначена переглянутою'))
def card_not_watched(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
) -> None:
    card = _card(portal, uow, streamer, title)
    assert not card.item.watched
    assert card.last_played is None
    assert card.plays == []


# --- Твір за назвою роздачі (features/legacy_import_search.feature) ---


@given(
    parsers.re(
        r'в історії старого агента лише роздача "(?P<release>[^"]*)", рік "(?P<year>[^"]*)"'
    )
)
def single_row(folder: Path, release: str, year: str) -> None:
    history_rows(
        folder,
        [
            [
                "дата",
                "фільм",
                "рік",
                "ресурс",
                "якість",
                "розмір",
                "сідери",
                "мова",
                "нотатка",
            ],
            ["2026-01-02", release, year, "Toloka", "1080p", "3 GB", "4", "UA", "—"],
        ],
    )


@given(
    parsers.parse(
        'Jellyfin знає серіал "{title}" з id {tmdb:d}, українською "{ua}", {year:d} року'
    )
)
def jellyfin_knows_series(
    jellyfin: LegacyJellyfin, title: str, tmdb: int, ua: str, year: int
) -> None:
    jellyfin.add(title, "tv", tmdb, year, ua, "/series.jpg")


@given(
    parsers.parse(
        'Jellyfin знає твір "{title}" з id {tmdb:d}, {year:d} року, російською "{ru}"'
    )
)
def jellyfin_knows_russian(
    jellyfin: LegacyJellyfin, title: str, tmdb: int, year: int, ru: str
) -> None:
    jellyfin.add(title, "movie", tmdb, year, title, "/russian.jpg", ru=ru)


def _release_works(
    portal: BlockingPortal, engine: AsyncEngine, release: str
) -> list[tuple[str | None, int | None]]:
    """(тип, id TMDB) твору кожного запису з цією назвою роздачі."""

    async def fetch() -> list[tuple[str | None, int | None]]:
        async with engine.connect() as conn:
            found = await conn.execute(
                text(
                    "SELECT w.kind, w.tmdb_id FROM views v "
                    "LEFT JOIN works w ON w.id = v.work_id "
                    "WHERE v.original_title = :release ORDER BY v.watched_at"
                ),
                {"release": release},
            )
            return [(row.kind, row.tmdb_id) for row in found]

    return portal.call(fetch)


@then(parsers.re(r'роздача "(?P<release>[^"]*)" належить твору з id (?P<tmdb>\d+)'))
def release_has_work(
    portal: BlockingPortal, engine: AsyncEngine, release: str, tmdb: str
) -> None:
    found = _release_works(portal, engine, release)
    assert [tmdb_id for _, tmdb_id in found] == [int(tmdb)]


@then(parsers.re(r'роздача "(?P<release>[^"]*)" без твору'))
def release_has_no_work(
    portal: BlockingPortal, engine: AsyncEngine, release: str
) -> None:
    assert _release_works(portal, engine, release) == [(None, None)]


@then(parsers.re(r'у звіті під "(?P<header>[^"]*)" є "(?P<line>[^"]*)"'))
def reported_under(outcome: Outcome, header: str, line: str) -> None:
    lines = outcome.out.splitlines()
    starts = [i for i, found in enumerate(lines) if found.startswith(header)]
    assert starts, outcome.out
    section = []
    for found in lines[starts[0] + 1 :]:
        if not found.startswith("- "):
            break
        section.append(found)
    assert any(line in found for found in section), outcome.out


# --- Файл відповідностей (features/legacy_import_mapping.feature) ---


@given("у теці файл відповідностей:")
@when("у теці файл відповідностей:")
def mapping_file(folder: Path, docstring: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / "work_map.json").write_text(docstring, encoding="utf-8")


@then(parsers.parse('записи "{release}" за днями належать творам "{expected}"'))
def works_by_day(
    portal: BlockingPortal, engine: AsyncEngine, release: str, expected: str
) -> None:
    days = [part.split(":")[0] for part in expected.split(", ")]
    found = _release_works(portal, engine, release)
    assert len(found) == len(days), found
    shown = ", ".join(
        f"{day}: {tmdb or '—'}" for day, (_, tmdb) in zip(days, found, strict=True)
    )
    assert shown == expected


@then(parsers.parse('у базі нема роздачі "{release}"'))
def release_absent(portal: BlockingPortal, engine: AsyncEngine, release: str) -> None:
    assert _release_works(portal, engine, release) == []


# --- Повторний запуск і нотатки (features/legacy_import_repeat.feature) ---


@then(parsers.parse('нотатка картки "{title}" містить "{note}"'))
def card_note_contains(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    title: str,
    note: str,
) -> None:
    assert note in _card(portal, uow, streamer, title).note.text


@given(
    parsers.parse(
        'Jellyfin знає серіал "{title}" з id {tmdb:d}, українською "{ua}", '
        'російською "{ru}", {year:d} року'
    )
)
def jellyfin_knows_russian_series(
    jellyfin: LegacyJellyfin, title: str, tmdb: int, ua: str, ru: str, year: int
) -> None:
    jellyfin.add(title, "tv", tmdb, year, ua, "/series.jpg", ru=ru)
