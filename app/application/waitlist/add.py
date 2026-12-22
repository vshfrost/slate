"""«⏳ Чекати» під результатом пошуку: тайтл із каталогу лягає в лист."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.media import CatalogUnavailable, TitleCatalog, TitleMatch
from application.ports.messenger import Messenger
from application.ports.searches import SearchRecord
from application.ports.waitlist import WaitEntry, WaitlistUnitOfWork
from application.waitlist import replies
from domain.identity.access import Action
from domain.identity.ids import UserId
from domain.search.releases import other_language, split_year


@dataclass(frozen=True, kw_only=True)
class AddToWaitlist:
    uow: Callable[[], WaitlistUnitOfWork]
    catalog: TitleCatalog
    messenger: Messenger
    clock: Clock
    ids: IdGenerator

    async def execute(self, record: SearchRecord, user_id: UserId) -> None:
        try:
            match = record.match or await self._find(record.query)
            if match is None:
                await self.messenger.send(replies.message(replies.UNKNOWN_WORK))
                return
            entry = await self._entry(match, user_id)
        except CatalogUnavailable:
            await self.messenger.send(replies.message(replies.CATALOG_DOWN))
            return
        async with self.uow() as tx:
            created = await tx.waitlist.add(entry)
            await tx.commit()
        await self.messenger.send(
            replies.added(entry) if created else replies.already(entry)
        )

    async def answer(
        self, action: Action, data: Mapping[str, object], user_id: UserId
    ) -> bool:
        """`False` — дані кнопки хибні."""
        return False

    async def _find(self, query: str) -> TitleMatch | None:
        """Пошук не дізнався твір (каталог тоді мовчав) — питаємо ще раз."""
        title, year = split_year(query, self.clock.now().year)
        return await self.catalog.find(title, year, other_language(title))

    async def _entry(self, match: TitleMatch, user_id: UserId) -> WaitEntry:
        work = await self.catalog.details(match)
        season = (
            await self.catalog.newest_season(match.tmdb_id)
            if match.kind == "tv"
            else None
        )
        return WaitEntry(
            id=self.ids.new(),
            kind=match.kind,
            tmdb_id=match.tmdb_id,
            ua=work.ua,
            en=work.en or ("" if work.ua else match.title),
            year=work.year,
            season=season,
            added_at=self.clock.now(),
            user_id=user_id,
        )
