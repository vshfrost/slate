"""Лист очікування з борди: список лише незнайденого, додавання за назвою, прибрати, «Ще чекаємо», знайдене.

Знайдене — запис листа з роздачами від перевірки (`WaitEntry.found`): його показує стіна, а не цей розділ.
Саме нічого не додається: стрім чи скачування лише після рішення людини.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID

from application.ports.media import CatalogUnavailable
from application.ports.posters import Posters, PosterUnavailable
from application.ports.waitlist import WaitEntry, WaitlistUnitOfWork
from application.settings.desk import CurrentSettings
from application.waitlist import replies
from application.waitlist.add import AddToWaitlist, Proposal
from application.waitlist.clicks import WaitClicks
from application.waitlist.show import WaitList
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.shared.errors import Conflict, InvalidValue, NotFound
from domain.waitlist.conditions import Conditions

MAX_QUERY = 200
NO_QUERY = "Напиши назву"
NO_ENTRY = "Запису вже нема в листі"
NO_ROW = "Такої роздачі нема"
NO_OFFER = "Пропозиція застаріла: знайдене змінилось"
NO_POSTER = "Постера нема"
STALE_PROPOSAL = "Пропозиція застаріла: спробуй ще раз"


@dataclass(frozen=True, slots=True)
class WaitResult:
    status: Literal["added", "already", "catalog_down"]
    message: str = ""


@dataclass(frozen=True, kw_only=True)
class WaitDesk:
    uow: Callable[[], WaitlistUnitOfWork]
    waiting: AddToWaitlist
    clicks: WaitClicks
    listing: WaitList
    posters: Posters
    settings: CurrentSettings | None = None

    async def items(self) -> list[WaitEntry]:
        """Лише те, чого ще чекаємо: найдавніші першими."""
        async with self.uow() as tx:
            entries = await tx.waitlist.all()
        return [entry for entry in entries if not entry.found]

    async def languages(self) -> tuple[str, ...]:
        """Мови з налаштувань у їхньому порядку: лише з них запис вибирає мови."""
        raise NotImplementedError

    async def change_conditions(
        self,
        entry_id: UUID,
        *,
        version: int,
        wanted: Conditions,
        season: int | None = None,
    ) -> WaitEntry:
        """Умови (і сезон серіалу, якщо вказано) запису, який людина бачила у `version`.

        Хтось змінив запис раніше — `StaleVersion`, чужі зміни не перезаписано. Сезон, що вже є в листі, — `Conflict`.
        """
        raise NotImplementedError

    async def proposal(self, text: str) -> Proposal:
        return await self.waiting.propose_query(_query(text))

    async def add(
        self, text: str, tmdb_id: int, kind: str, user_id: UserId
    ) -> WaitResult:
        """Лише твір, який лист щойно запропонував на цю назву."""
        proposal = await self.proposal(text)
        if proposal.problem:
            return WaitResult("catalog_down", proposal.problem)
        offered = [proposal.sure] if proposal.sure is not None else proposal.options
        match = next(
            (m for m in offered if (m.tmdb_id, m.kind) == (tmdb_id, kind)), None
        )
        if match is None:
            raise Conflict(STALE_PROPOSAL)
        try:
            _, created = await self.waiting.add_work(match, user_id)
        except CatalogUnavailable:
            return WaitResult("catalog_down", replies.CATALOG_DOWN)
        return WaitResult("added" if created else "already")

    async def remove(self, entry_id: UUID) -> None:
        async with self.uow() as tx:
            if await tx.waitlist.get(entry_id, for_update=True) is None:
                raise NotFound(NO_ENTRY)
            await tx.waitlist.remove(entry_id)
            await tx.commit()

    async def keep(self, entry_id: UUID) -> None:
        if not await self.listing.keep(entry_id):
            raise NotFound(NO_ENTRY)

    async def order(
        self, entry_id: UUID, number: int, action: Action, user_id: UserId
    ) -> None:
        """Роздача зі знайденого: ті самі задачі, що й кнопки Telegram; запис прибере задача, коли вдасться."""
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        if entry is None:
            raise NotFound(NO_ENTRY)
        if entry.offer is None:
            raise Conflict(NO_OFFER)
        # Картка показує повну видачу пошуку: номер — місце роздачі в ній. Старша пропозиція — лише кнопки Telegram.
        record = entry.offer.record
        rows = entry.offer.rows if record is None else record.rows
        if not 1 <= number <= len(rows):
            raise NotFound(NO_ROW)
        chosen = replace(entry, offer=replace(entry.offer, rows=rows))
        await self.clicks.order(action, chosen, number, user_id, channel=Channel.BOARD)

    async def poster(self, entry_id: UUID) -> bytes:
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        if entry is None or entry.poster is None:
            raise NotFound(NO_POSTER)
        try:
            return await self.posters.fetch(entry.poster)
        except PosterUnavailable as error:
            raise NotFound(NO_POSTER) from error


def _query(text: str) -> str:
    query = " ".join(text.split())[:MAX_QUERY]
    if not query:
        raise InvalidValue("query", NO_QUERY)
    return query
