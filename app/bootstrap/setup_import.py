"""Імпорт зі старого агента для майстра `slate setup`: база й `bootstrap.import_legacy` (docs/import.md)."""

import asyncio
import contextlib
import io
import os
from collections.abc import Callable, Mapping
from unittest import mock

from sqlalchemy import text

from application.ports.media import TitleCatalog
from application.ports.setup import ChatPerson, LegacyFolder
from application.setup.wizard import SetupError
from bootstrap.import_legacy import main
from bootstrap.settings import DatabaseSettings
from infrastructure.db.engine import create_engine
from infrastructure.setup.legacy import inspect_folder


class LegacyImporter:
    """`env` читає `slate.env` при кожному виклику (база, TMDB); без нього — середовище процесу."""

    def __init__(
        self,
        env: Callable[[], Mapping[str, str]] | None = None,
        *,
        catalog: TitleCatalog | None = None,
    ) -> None:
        self._env = env
        self._catalog = catalog

    def inspect(self, folder: str) -> LegacyFolder:
        return inspect_folder(folder)

    def chat_people(self) -> list[ChatPerson]:
        with self._environment():
            return asyncio.run(_people())

    def run(
        self, folder: str, users: Mapping[str, str], waitlist_owner: str | None
    ) -> str:
        arguments = [folder]
        for name, chat_user_id in users.items():
            arguments += ["--user", f"{name}={chat_user_id}"]
        if waitlist_owner:
            arguments += ["--waitlist-owner", waitlist_owner]
        out, err = io.StringIO(), io.StringIO()
        with (
            self._environment(),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = main(arguments, catalog=self._catalog)
        if code != 0:
            raise SetupError(err.getvalue().strip())
        return out.getvalue().rstrip()

    def _environment(self) -> contextlib.AbstractContextManager[object]:
        return mock.patch.dict(os.environ, self._env() if self._env else {})


async def _people() -> list[ChatPerson]:
    engine = create_engine(DatabaseSettings().database_url.get_secret_value())
    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text(
                    "SELECT chat_user_id, name FROM telegram_users ORDER BY name, chat_user_id"
                )
            )
            return [
                ChatPerson(row.name or row.chat_user_id, row.chat_user_id)
                for row in result
            ]
    finally:
        await engine.dispose()
