"""Налаштування на AsyncSession того ж unit of work."""

from collections.abc import Mapping
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.job_queue import JsonValue
from application.ports.settings import StoredSetting
from infrastructure.db.settings.tables import SettingRow

# Довільне число: один замок на всі правки налаштувань.
SETTINGS_LOCK = 0x534C_5345_5454


class SqlAlchemySettingsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def all(self) -> Mapping[str, StoredSetting]:
        rows = await self._session.scalars(select(SettingRow))
        return {
            row.key: StoredSetting(value=row.value, changed_at=row.changed_at)
            for row in rows
        }

    async def lock(self) -> None:
        await self._session.execute(select(func.pg_advisory_xact_lock(SETTINGS_LOCK)))

    async def add_missing(self, values: Mapping[str, JsonValue]) -> None:
        if not values:
            return
        await self._session.execute(
            insert(SettingRow)
            .values(
                [
                    {"key": key, "value": value, "changed_at": None}
                    for key, value in values.items()
                ]
            )
            .on_conflict_do_nothing(index_elements=[SettingRow.key])
        )

    async def put(self, values: Mapping[str, JsonValue], at: datetime) -> None:
        if not values:
            return
        statement = insert(SettingRow).values(
            [
                {"key": key, "value": value, "changed_at": at}
                for key, value in values.items()
            ]
        )
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[SettingRow.key],
                set_={
                    "value": statement.excluded.value,
                    "changed_at": statement.excluded.changed_at,
                },
            )
        )
