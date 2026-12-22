"""Перенесення даних старого агента: `python -m bootstrap.import_legacy <тека>` (docs/import.md)."""

import argparse
import asyncio
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy.exc import SQLAlchemyError

from application.board.author import BoardAuthor
from application.legacy.import_legacy import ImportLegacy, ImportReport
from application.ports.legacy import LegacyData, LegacyDataError
from application.ports.media import CatalogUnavailable
from bootstrap.catalog import build_catalog
from bootstrap.settings import Settings
from domain.identity.user import ChatUserId
from domain.shared.errors import InvalidValue
from infrastructure.db.engine import create_engine
from infrastructure.db.unit_of_work import unit_of_work_factory
from infrastructure.ids import UuidGenerator
from infrastructure.legacy.files import read_folder


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m bootstrap.import_legacy",
        description="Переносить дані torrserver-agent у базу slate.",
    )
    parser.add_argument("folder", type=Path, help="тека з файлами старого агента")
    parser.add_argument(
        "--user",
        action="append",
        default=[],
        metavar="ІМʼЯ=ID",
        help="хто це в чаті, коли імʼя старого агента не збігається з імʼям у slate",
    )
    parser.add_argument(
        "--waitlist-owner",
        metavar="ІМʼЯ",
        help="хто додав старий лист очікування (обовʼязково, якщо лист не порожній)",
    )
    options = parser.parse_args(arguments)
    try:
        data = read_folder(options.folder)
        users = _users(options.user)
        report = asyncio.run(_import(data, users, options.waitlist_owner))
    except (LegacyDataError, CatalogUnavailable) as error:
        return _fail(str(error))
    except InvalidValue as error:
        return _fail(error.message)
    except SQLAlchemyError as error:
        # Текст помилки містить дані запиту: показуємо лише її тип.
        return _fail(f"база відхилила запит ({type(error).__name__})")
    sys.stdout.write(_render(report, data.missing))
    return 0


async def _import(
    data: LegacyData,
    users: Mapping[str, ChatUserId],
    waitlist_owner: str | None,
) -> ImportReport:
    settings = Settings()
    engine = create_engine(settings.database_url.get_secret_value())
    try:
        uow = unit_of_work_factory(engine)
        use_case = ImportLegacy(
            uow=uow,
            catalog=build_catalog(settings, engine),
            zone=ZoneInfo(settings.timezone),
        )
        author = None
        if settings.chat() is None:
            # Без Telegram людей чату нема: записи належать тому, хто діє з борди.
            board = BoardAuthor(
                uow=uow, ids=UuidGenerator(), bootstrap=settings.bootstrap_users
            )
            author = (await board.resolve()).id
        return await use_case.execute(data, users, waitlist_owner, author)
    finally:
        await engine.dispose()


def _users(values: Sequence[str]) -> dict[str, ChatUserId]:
    users = {}
    for value in values:
        name, separator, chat_user_id = value.partition("=")
        if not name or not separator:
            raise LegacyDataError(f"--user задається як `імʼя=id`, а не `{value}`")
        users[name] = ChatUserId(chat_user_id)
    return users


def _render(report: ImportReport, missing: Sequence[str]) -> str:
    lines = [
        f"- {label}: перенесено {tally.added}, вже було {tally.present}"
        for label, tally in (
            ("історія переглянутого", report.views),
            ("серіали", report.series),
            ("лист очікування", report.waiting),
            ("журнал замірів швидкості", report.samples),
        )
    ]
    lines += [f"- {name}: файла нема" for name in missing]
    if report.skipped:
        lines.append("Не перенесено (додай вручну):")
        lines += [f"- {line}" for line in report.skipped]
    return "\n".join(lines) + "\n"


def _fail(reason: str) -> int:
    sys.stderr.write(f"Помилка, в базі нічого не змінено: {reason}\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
