"""Кроки для features/setup_import_report.feature: крок `import` на справжньому імпорті й базі."""

import shutil
from pathlib import Path

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from bootstrap.setup_import import LegacyImporter
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from tests.support.ids import SequentialIds
from tests.support.legacy_catalog import LegacyJellyfin
from tests.support.setup import FakeNetwork, FakeUfw, Session

scenarios("features/setup_import_report.feature")

SAMPLES = Path(__file__).resolve().parents[1] / "support" / "legacy"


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


@pytest.fixture(autouse=True)
def _jellyfin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Каталог назв — справжній адаптер Jellyfin, мережа — фейковий Jellyfin."""
    LegacyJellyfin().install(monkeypatch)


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def folder(tmp_path: Path, session: Session) -> Path:
    path = tmp_path / "old-agent"
    session.answers["IMPORT_FOLDER"] = str(path)
    return path


@given(parsers.parse('користувачі чату "{first}" і "{second}"'))
def people(
    portal: BlockingPortal, uow: UnitOfWorkFactory, first: str, second: str
) -> None:
    entries = [
        ProvisionEntry(ChatUserId("1001"), Role.ADMIN),
        ProvisionEntry(ChatUserId("1002"), Role.USER),
    ]
    portal.call(ProvisionUsers(uow=uow, ids=SequentialIds()).execute, entries)

    async def rename() -> None:
        async with uow() as tx:
            for chat_user_id, name in (("1001", first), ("1002", second)):
                user = await tx.users.find_by_chat_user_id(ChatUserId(chat_user_id))
                assert user is not None
                await tx.users.set_name(user.id, name)
            await tx.commit()

    portal.call(rename)


@given("тека старого агента з прикладовими файлами")
def samples(folder: Path) -> None:
    shutil.copytree(SAMPLES, folder)


@given(parsers.parse('у файлі "{name}" замінено "{old}" на "{new}"'))
def edited(folder: Path, name: str, old: str, new: str) -> None:
    path = folder / name
    content = path.read_text(encoding="utf-8")
    assert old in content
    path.write_text(content.replace(old, new), encoding="utf-8")


@given("у теці файл відповідностей:")
def mapping_file(folder: Path, docstring: str) -> None:
    (folder / "work_map.json").write_text(docstring, encoding="utf-8")


def run_step(session: Session) -> None:
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(FakeUfw()),
        legacy=LegacyImporter(),
    )
    session.output.clear()
    session.error = None
    try:
        Setup(steps, session.prompter(), session.settings).run("import")
    except SetupError as error:
        session.error = error


@given('крок "import" уже пройдено')
def already_done(session: Session) -> None:
    run_step(session)
    assert session.error is None, session.error


@when('запускають крок "import"')
def run_import(session: Session) -> None:
    run_step(session)


@then(parsers.parse('майстер зупинився з помилкою, що називає "{name}"'))
def stopped_naming(session: Session, name: str) -> None:
    assert isinstance(session.error, SetupError)
    assert name in str(session.error)


@then(
    parsers.parse(
        "в базі переглядів {views:d}, серіалів {series:d}, "
        "очікувань {waiting:d}, замірів {samples:d}"
    )
)
def counts(
    session: Session,
    portal: BlockingPortal,
    engine: AsyncEngine,
    views: int,
    series: int,
    waiting: int,
    samples: int,
) -> None:
    async def fetch() -> tuple[int, ...]:
        async with engine.connect() as conn:
            result = await conn.execute(
                text(
                    "SELECT (SELECT count(*) FROM views),"
                    " (SELECT count(*) FROM series_watches),"
                    " (SELECT count(*) FROM waitlist),"
                    " (SELECT count(*) FROM speed_samples)"
                )
            )
            return tuple(result.one())

    assert portal.call(fetch) == (views, series, waiting, samples)


@then(parsers.parse('запис історії "{title}" належить твору з id {tmdb:d}'))
def view_has_work(
    portal: BlockingPortal, engine: AsyncEngine, title: str, tmdb: int
) -> None:
    async def fetch() -> list[int | None]:
        async with engine.connect() as conn:
            found = await conn.execute(
                text(
                    "SELECT w.tmdb_id FROM views v "
                    "LEFT JOIN works w ON w.id = v.work_id WHERE v.title = :title"
                ),
                {"title": title},
            )
            return [row.tmdb_id for row in found]

    assert portal.call(fetch) == [tmdb]
