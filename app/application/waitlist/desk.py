"""Лист очікування з борди: список усіх записів зі станом, додавання за назвою, умови запису, прибрати, «Ще чекаємо», знайдене.

Знайдене — запис листа з роздачами від перевірки (`WaitEntry.found`): його показує стіна, а не цей розділ.
Саме нічого не додається: стрім чи скачування лише після рішення людини.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue
from application.ports.media import CatalogUnavailable
from application.ports.posters import Posters, PosterUnavailable
from application.ports.searches import SearchUnitOfWork
from application.ports.waitlist import CheckState, WaitEntry, WaitlistUnitOfWork
from application.settings.desk import CurrentSettings
from application.waitlist import replies
from application.waitlist.add import AddToWaitlist, Proposal
from application.waitlist.check_job import WAIT_CHECK_JOB, check_payload
from application.waitlist.clicks import WaitClicks
from application.waitlist.now import NO_ENTRY, CheckWaitNow
from application.waitlist.show import WaitList
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.shared.errors import Conflict, InvalidValue, NotFound, StaleVersion
from domain.waitlist.conditions import Conditions, choose

MAX_QUERY = 200
NO_QUERY = "Напиши назву"
NO_POSTER = "Постера нема"
STALE_PROPOSAL = "Пропозиція застаріла: спробуй ще раз"
NO_SEASON = "Сезон можна вибрати лише для серіалу"
SEASON_FROM_ONE = "Сезон — число від 1"
SEASON_TAKEN = "Цей сезон уже в листі очікування"


@dataclass(frozen=True, slots=True)
class WaitResult:
    status: Literal["added", "already", "catalog_down"]
    message: str = ""
    entry: WaitEntry | None = (
        None  # запис, який додано чи який уже був; `None` — не додано
    )


@dataclass(frozen=True, slots=True)
class NewWait:
    """Що людина додає в лист: твір із пропозиції листа, сезон серіалу й умови (не вказано — найновіший і початкові)."""

    query: str
    tmdb_id: int
    kind: str
    season: int | None = None
    wanted: Conditions | None = None


@dataclass(frozen=True, kw_only=True)
class WaitDesk:
    uow: Callable[[], WaitlistUnitOfWork]
    waiting: AddToWaitlist
    clicks: WaitClicks
    listing: WaitList
    posters: Posters
    settings: CurrentSettings
    searches: Callable[[], SearchUnitOfWork]
    queue: JobQueue
    clock: Clock

    async def items(self) -> list[WaitEntry]:
        """Усі записи зі станом (`WaitEntry.found`), також ті, для яких уже щось знайдено: найдавніші першими."""
        async with self.uow() as tx:
            return await tx.waitlist.all()

    async def check_states(self, entries: list[WaitEntry]) -> dict[UUID, CheckState]:
        """Стан перевірки кожного запису: чи йде, хід, час останньої й причина невдачі.

        Ручна й планова перевірки одного запису — одна перевірка (`WaitEntry.checking`), тож хід у них спільний.
        """
        running = [entry.checking for entry in entries if entry.checking is not None]
        records = {}
        if running:
            async with self.searches() as tx:
                for search_id in running:
                    record = await tx.searches.get(search_id)
                    if record is not None:
                        records[search_id] = record
        states = {}
        for entry in entries:
            record = None if entry.checking is None else records.get(entry.checking)
            states[entry.id] = CheckState(
                checking=record is not None,
                checked=0
                if record is None
                else sum(bool(r.check) for r in record.rows),
                total=0 if record is None else len(record.rows),
                at=entry.checked_at,
                error=entry.check_error,
            )
        return states

    async def check_now(self, entry_id: UUID) -> None:
        """«Перевірити зараз»: `NotFound`, коли запису нема."""
        await CheckWaitNow(uow=self.uow, queue=self.queue, clock=self.clock).execute(
            entry_id
        )

    async def languages(self) -> tuple[str, ...]:
        """Мови з налаштувань у їхньому порядку: лише з них запис вибирає мови."""
        return (await self.settings.current()).languages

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
        Інший сезон — це інша перевірка: збережені якості, перевірку й пропозицію попереднього сезону скидаємо.
        """
        conditions = choose(wanted, available=await self.languages())
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id, for_update=True)
            if entry is None:
                raise NotFound(NO_ENTRY)
            if entry.version != version:
                raise StaleVersion(version, entry.version)
            changed = replace(entry, conditions=conditions, version=version + 1)
            fresh = _search_changed(entry.conditions, conditions)
            if season is not None and season != entry.season:
                _check_season(entry, season, await tx.waitlist.all())
                changed = replace(
                    changed,
                    season=season,
                    qualities={},
                    checking=None,
                    offer=None,
                    checked_at=None,
                    check_error="",
                    auto=None,
                )
                fresh = True
            elif fresh:
                # Перевірка, що йде, шукає за старими умовами: її результат не застосуємо.
                changed = replace(changed, checking=None)
            await tx.waitlist.change(changed)
            await tx.commit()
        if fresh:
            await self.queue.enqueue(
                WAIT_CHECK_JOB,
                check_payload(changed),
                unique_key=f"{WAIT_CHECK_JOB}:{changed.id.hex}:v{changed.version}",
                run_at=self.clock.now(),
            )
        return changed

    async def proposal(self, text: str) -> Proposal:
        return await self.waiting.propose_query(_query(text))

    async def add(self, new: NewWait, user_id: UserId) -> WaitResult:
        """Лише твір, який лист щойно запропонував на цю назву.

        Хибні сезон чи умови — `InvalidValue` з назвою поля, нічого не створено.
        """
        proposal = await self.proposal(new.query)
        if proposal.problem:
            return WaitResult("catalog_down", proposal.problem)
        offered = [proposal.sure] if proposal.sure is not None else proposal.options
        match = next(
            (m for m in offered if (m.tmdb_id, m.kind) == (new.tmdb_id, new.kind)), None
        )
        if match is None:
            raise Conflict(STALE_PROPOSAL)
        conditions = (
            None
            if new.wanted is None
            else choose(new.wanted, available=await self.languages())
        )
        try:
            if new.season is not None:
                await self.waiting.check_season(match, new.season)
            entry, created = await self.waiting.add_work(
                match, user_id, new.season, conditions
            )
        except CatalogUnavailable:
            return WaitResult("catalog_down", replies.CATALOG_DOWN)
        return WaitResult("added" if created else "already", entry=entry)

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
        await self.clicks.order_listed(entry_id, number, action, user_id, Channel.BOARD)

    async def poster(self, entry_id: UUID) -> bytes:
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        if entry is None or entry.poster is None:
            raise NotFound(NO_POSTER)
        try:
            return await self.posters.fetch(entry.poster)
        except PosterUnavailable as error:
            raise NotFound(NO_POSTER) from error


def _search_changed(before: Conditions, after: Conditions) -> bool:
    """Чи міняє правка те, що шукаємо й що годиться (автододавання на пошук не впливає)."""
    return replace(before, auto_add=after.auto_add) != after


def _query(text: str) -> str:
    query = " ".join(text.split())[:MAX_QUERY]
    if not query:
        raise InvalidValue("query", NO_QUERY)
    return query


def _check_season(entry: WaitEntry, season: int, entries: list[WaitEntry]) -> None:
    if entry.kind != "tv":
        raise InvalidValue("season", NO_SEASON)
    if season < 1:
        raise InvalidValue("season", SEASON_FROM_ONE)
    if any(
        other.id != entry.id
        and (other.kind, other.tmdb_id, other.season)
        == (entry.kind, entry.tmdb_id, season)
        for other in entries
    ):
        raise Conflict(SEASON_TAKEN)
