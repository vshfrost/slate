"""Пошук з борди: запуск, стан, дії з рядком і «Чекати». Результат той самий, що й у чаті, лише без кнопок."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal, Protocol
from uuid import UUID

from application.download.space import SpaceLeft
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.media import CatalogUnavailable, TitleMatch
from application.ports.searches import SearchRecord, SearchUnitOfWork
from application.ports.viewing import ViewingUnitOfWork
from application.search import board_view
from application.search.board_view import SearchView
from application.search.clicks import SearchClicks
from application.search.owned import Owned, OwnedLookup
from application.search.selection import Selection, TitleLookup
from application.search.start import MAX_QUERY, SEARCH_JOB
from application.stream import replies as stream_replies
from application.waitlist import replies as wait_replies
from application.waitlist.add import AddToWaitlist, Proposal
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.search.errors import NeedsConfirmation, NeedsReplaceConfirmation
from domain.shared.errors import Conflict, InvalidValue, NotFound

NO_QUERY = "Напиши, що шукати"
NO_SEARCH = "Пошук не знайдено"
NO_ROW = "Такої роздачі нема"
QUESTION = "Роздача не перевірена чи не радить цю дію: підтверди, що додати"
STALE_PROPOSAL = "Пропозиція застаріла: спробуй ще раз"


class DeskUnitOfWork(SearchUnitOfWork, ViewingUnitOfWork, Protocol):
    """Пошук і твори додавань в одній транзакції."""


@dataclass(frozen=True, slots=True)
class Confirmed:
    """Що людина вже підтвердила: роздачу проти поради рядка; заміну скачаної версії."""

    question: bool = False
    replace: bool = False


@dataclass(frozen=True, slots=True)
class Added:
    """`added` порожньо — задачу поставлено; інакше роздача вже є, і це її позначка."""

    added: str


@dataclass(frozen=True, slots=True)
class WaitResult:
    status: Literal["added", "already", "catalog_down"]
    message: str = ""


@dataclass(frozen=True, kw_only=True)
class SearchDesk:
    uow: Callable[[], DeskUnitOfWork]
    queue: JobQueue
    ids: IdGenerator
    clock: Clock
    owned: OwnedLookup
    clicks: SearchClicks
    waiting: AddToWaitlist
    titles: TitleLookup
    space: SpaceLeft | None = None

    async def start(
        self, text: str, user_id: UserId, selection: Selection | None = None
    ) -> UUID:
        """Записує пошук і ставить задачу: трекерів питає воркер, а не людина, що друкує.

        Вибраний тайтл перевіряється тут: нема такого чи каталог мовчить — помилка, пошук не стартує.
        Знайдений тайтл одразу лежить у записі: сторінка пошуку показує його до відповіді трекерів.
        """
        query = " ".join(text.split())[:MAX_QUERY]
        if not query:
            raise InvalidValue("query", NO_QUERY)
        match = None if selection is None else await self.titles.match(selection)
        search_id = self.ids.new()
        record = SearchRecord(
            id=search_id,
            query=query,
            created_at=self.clock.now(),
            message_id="",
            rows=(),
            user_id=user_id,
            channel=Channel.BOARD,
            pending=True,
            match=match,
            title="" if match is None else match.title,
            year=None if match is None else match.year,
            chosen=match is not None,
            season=None if selection is None else selection.season,
        )
        async with self.uow() as tx:
            await tx.searches.save(record)
            await tx.commit()
        payload: dict[str, JsonValue] = {
            "search_id": search_id.hex,
            "query": query,
            "user_id": str(user_id),
            "channel": Channel.BOARD.value,
        }
        if selection is not None:
            payload.update(selection.payload())
        await self.queue.enqueue(SEARCH_JOB, payload)
        return search_id

    async def view(self, search_id: UUID) -> SearchView:
        async with self.uow() as tx:
            record = await tx.searches.get(search_id)
        if record is None:
            raise NotFound(NO_SEARCH)
        status = board_view.status_of(record, self.clock.now())
        if status in ("ready", "checking"):
            owned = await self.owned.snapshot()
            on_tv = await self._on_tv(record, owned)
            record = await self._with_space(record)
        else:
            owned, on_tv = Owned(frozenset(), {}), False
        return board_view.view_of(record, status=status, owned=owned, on_tv=on_tv)

    async def _with_space(self, record: SearchRecord) -> SearchRecord:
        """Залишок місця рахується при читанні, як у чаті при надсиланні результату."""
        if self.space is None:
            return record
        left, counted = await self.space.for_search()
        return replace(record, space_left=left, space_counted=counted)

    async def add(
        self,
        search_id: UUID,
        number: int,
        action: Action,
        *,
        confirmed: Confirmed,
        user_id: UserId,
    ) -> Added:
        """Стрім чи скачування; проти поради рядка — лише з підтвердженням. Дубля не додає."""
        record = await self._fresh(search_id)
        if not 1 <= number <= len(record.rows):
            raise NotFound(NO_ROW)
        if not confirmed.question and board_view.needs_question(
            action, record.rows[number - 1]
        ):
            raise NeedsConfirmation(QUESTION)
        row = record.rows[number - 1]
        if (
            action is Action.STREAM
            and not confirmed.replace
            and (titles := await self.clicks.replaced(record, row))
        ):
            raise NeedsReplaceConfirmation(stream_replies.replace_text(titles))
        label = await self.clicks.add(action, record, number, user_id, Channel.BOARD)
        return Added(label)

    async def proposal(self, search_id: UUID) -> Proposal:
        return await self.waiting.propose(await self._fresh(search_id))

    async def wait(
        self, search_id: UUID, tmdb_id: int, kind: str, user_id: UserId
    ) -> WaitResult:
        """Лист очікування: лише твір, який сам пошук щойно запропонував."""
        proposal = await self.proposal(search_id)
        if proposal.problem:
            return WaitResult("catalog_down", proposal.problem)
        offered = [proposal.sure] if proposal.sure is not None else proposal.options
        match = next(
            (m for m in offered if (m.tmdb_id, m.kind) == (tmdb_id, kind)), None
        )
        if match is None:
            raise Conflict(STALE_PROPOSAL)
        try:
            _, created = await self.waiting.add_work(
                match, user_id, proposal.season if proposal.chosen else None
            )
        except CatalogUnavailable:
            return WaitResult("catalog_down", wait_replies.CATALOG_DOWN)
        return WaitResult("added" if created else "already")

    async def _fresh(self, search_id: UUID) -> SearchRecord:
        async with self.uow() as tx:
            record = await tx.searches.get(search_id)
        if record is None:
            raise NotFound(NO_SEARCH)
        if board_view.status_of(record, self.clock.now()) == "expired":
            raise Conflict(board_view.EXPIRED)
        return record

    async def _on_tv(self, record: SearchRecord, owned: Owned) -> bool:
        """Тайтл уже на телевізорі: його роздача, яку slate додавав раніше, ще на стрімі чи в скачуваннях, або це одна з знайдених."""
        if any(row.info_hash and owned.label(row.info_hash) for row in record.rows):
            return True
        match: TitleMatch | None = record.match
        if match is None:
            return False
        async with self.uow() as tx:
            hashes = await tx.viewing.hashes_of_work(
                kind=match.kind, tmdb_id=match.tmdb_id
            )
        return any(owned.label(h) for h in hashes)
