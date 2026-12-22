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
from domain.waitlist.confirm_title import sure_match


@dataclass(frozen=True, kw_only=True)
class AddToWaitlist:
    uow: Callable[[], WaitlistUnitOfWork]
    catalog: TitleCatalog
    messenger: Messenger
    clock: Clock
    ids: IdGenerator

    async def execute(self, record: SearchRecord, user_id: UserId) -> None:
        """Нічого не додає: питає, чи це той твір, або дає вибрати з варіантів."""
        title, year = split_year(record.query, self.clock.now().year)
        try:
            found = await self.catalog.candidates(title, year, other_language(title))
            sure = sure_match(title, year, found)
            if not found:
                reply = replies.message(replies.UNKNOWN_WORK)
            elif sure is None:
                reply = replies.choose(found[: replies.CHOICES], user_id)
            else:
                season = (
                    await self.catalog.newest_season(sure.tmdb_id)
                    if sure.kind == "tv"
                    else None
                )
                reply = replies.confirm(sure, season, user_id)
        except CatalogUnavailable:
            reply = replies.message(replies.CATALOG_DOWN)
        await self.messenger.send(reply)

    async def answer(
        self, action: Action, data: Mapping[str, object], user_id: UserId
    ) -> bool:
        """«Так», вибраний варіант чи «Ні»; чужі натискання ігноруємо. `False` — дані кнопки хибні."""
        if data.get("u") != str(user_id):
            return data.get("u") is not None
        if action is Action.WAIT_NONE:
            await self.messenger.send(replies.message(replies.NOT_ADDED))
            return True
        tmdb_id, kind, name = data.get("t"), data.get("k"), data.get("n")
        if (
            type(tmdb_id) is not int
            or kind not in ("movie", "tv")
            or not isinstance(name, str)
        ):
            return False
        await self._add(TitleMatch(tmdb_id=tmdb_id, kind=kind, title=name), user_id)
        return True

    async def _add(self, match: TitleMatch, user_id: UserId) -> None:
        try:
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
