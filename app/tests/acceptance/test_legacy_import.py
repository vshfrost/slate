"""Кроки для features/legacy_import.feature: команда `python -m bootstrap.import_legacy`."""

import shutil
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import ValidationError
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.board.author import BoardAuthor
from application.identity.provision import ProvisionEntry, ProvisionUsers
from bootstrap.import_legacy import main
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.ids import SequentialIds
from tests.support.legacy_catalog import LegacyJellyfin
from tests.support.telegram import register_person

scenarios(
    "features/legacy_import.feature",
    "features/legacy_import_errors.feature",
    "features/legacy_import_no_telegram.feature",
)

# Хто отримує старий лист очікування у сценаріях, де це не предмет перевірки.
OWNER = ["--waitlist-owner", "ivan"]
SAMPLES = Path(__file__).resolve().parents[1] / "support" / "legacy"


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
        "CHAT_TOKEN": "t" * 16,
        "NOTIFICATOR_URL": "http://notificator.invalid",
        "NOTIFICATOR_TOKEN": "n" * 16,
        "CHAT_CALLBACK_URL": "http://slate.invalid/chat/action",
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


@given(parsers.parse('у файлі "{name}" замінено "{old}" на "{new}"'))
def edited(folder: Path, name: str, old: str, new: str) -> None:
    path = folder / name
    content = path.read_text(encoding="utf-8")
    assert old in content
    path.write_text(content.replace(old, new), encoding="utf-8")


@given(parsers.parse('з теки прибрано файл "{name}"'))
def removed(folder: Path, name: str) -> None:
    (folder / name).unlink()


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
        "CHAT_TOKEN",
        "NOTIFICATOR_URL",
        "NOTIFICATOR_TOKEN",
        "CHAT_CALLBACK_URL",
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
