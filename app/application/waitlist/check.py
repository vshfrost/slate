"""Планова перевірка листа очікування: той самий пошук, що й у чаті, лише за розкладом.

`WaitSearch` шукає тайтл і ставить перевірки роздач; їх виконує `SearchCheck` пошуку, з черги після людини.
Коли всі перевірено, `DeliverWait` вирішує, чи писати про знайдене.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from application.download.space import SpaceLeft
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.media import CatalogUnavailable, TitleMatch
from application.ports.messenger import Messenger
from application.ports.searches import SEARCH_TTL, SearchRecord, SearchUnitOfWork
from application.ports.waitlist import Offer, WaitEntry, WaitlistUnitOfWork
from application.search import replies as search_replies
from application.search.run import RunSearch
from application.settings.desk import CurrentSettings
from application.settings.profile import CurrentProfile
from application.waitlist import replies
from domain.identity.ids import UserId
from domain.jobs.cron import daily
from domain.waitlist.wait_picks import improved, in_season, legacy_quality, quality_of

WAIT_SCAN_JOB = "wait_scan"
WAIT_CHECK_JOB = "wait_check"
# Перевірка триває хвилини й навантажує трекери й TorrServer: тайтли йдуть із паузою,
# щоб лист не зайняв усі місця воркера.
SPACING = timedelta(minutes=5)


@dataclass(frozen=True, kw_only=True)
class ScanWaitlist:
    uow: Callable[[], WaitlistUnitOfWork]
    queue: JobQueue
    clock: Clock
    settings: CurrentSettings

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        now = self.clock.now()
        # Ключ слота: повтор цієї задачі не ставить перевірки вдруге.
        current = await self.settings.current()
        zone = ZoneInfo(current.timezone)
        slot = max(cron.latest_slot(now, zone) for cron in daily(current.wait_times))
        async with self.uow() as tx:
            entries = await tx.waitlist.all()
        for position, entry in enumerate(entries):
            await self.queue.enqueue(
                WAIT_CHECK_JOB,
                {
                    "wait_id": entry.id.hex,
                    "user_id": None if entry.user_id is None else str(entry.user_id),
                },
                unique_key=f"{WAIT_CHECK_JOB}:{entry.id.hex}:{slot.isoformat()}",
                run_at=now + position * SPACING,
            )


@dataclass(frozen=True, kw_only=True)
class WaitSearch:
    """Задача `wait_check`: пошук для запису листа, перевірки роздач далі йдуть задачами пошуку."""

    uow: Callable[[], WaitlistUnitOfWork]
    searches: Callable[[], SearchUnitOfWork]
    search: RunSearch
    clock: Clock
    ids: IdGenerator

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Збій Prowlarr — повтор задачі; перевірка, що вже йде, вдруге не стартує."""
        entry_id = UUID(hex=str(payload["wait_id"]))
        author = payload.get("user_id")
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        if entry is None:
            return
        running = await self._running(entry)
        if running is not None:
            # Перезапуск міг урвати постановку перевірок: ключі задач не дають їх задвоїти.
            await self.search.enqueue_checks(running, author)
            return
        match = await self._match(entry)
        query = entry.en or entry.ua
        year = entry.year if entry.kind == "movie" else None
        found = await self.search.collect(
            query if year is None else f"{query} {year}",
            match,
            title=query,
            year=year,
        )
        # Серіал — лише роздачі потрібного сезону: решту не перевіряємо.
        found = replace(
            found,
            rows=tuple(r for r in found.rows if in_season(r.title, entry.season)),
        )
        record = await self.search.store(
            found,
            search_id=self.ids.new(),
            query=query,
            match=match,
            user_id=None if author is None else UserId.parse(str(author)),
            channel=None,
            wait_id=entry.id,
        )
        # Перевірка записана раніше, ніж поставлені задачі: останній висновок знайде її.
        if await self._start(entry.id, record.id):
            await self.search.enqueue_checks(record, author)

    async def _running(self, entry: WaitEntry) -> SearchRecord | None:
        """Пошук, що ще перевіряє тайтл; `None` — перевірки нема (чи пошук прострочений, чи вже весь перевірений)."""
        if entry.checking is None:
            return None
        async with self.searches() as tx:
            record = await tx.searches.get(entry.checking)
        if record is None or self.clock.now() - record.created_at >= SEARCH_TTL:
            return None
        # Усе перевірено, а надсилання не відбулось: перевірку починаємо наново, а не чекаємо добу.
        return record if search_replies.is_checking(record) else None

    async def _start(self, entry_id: UUID, search_id: UUID) -> bool:
        """`False` — тайтл прибрали, поки йшов пошук."""
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id, for_update=True)
            if entry is None:
                return False
            await tx.waitlist.save(replace(entry, checking=search_id))
            await tx.commit()
        return True

    async def _match(self, entry: WaitEntry) -> TitleMatch:
        """Твір запису. Тривалість фільму, а з нею й порада, є лише за IMDb-id, якого в записі нема.

        Каталог мовчить — шукаємо без id: повідомлення не буде, наступна перевірка спитає знову.
        """
        match = TitleMatch(tmdb_id=entry.tmdb_id, kind=entry.kind, title=entry.name)
        if entry.kind != "movie":
            return match
        try:
            work = await self.search.catalog.facts(match)
        except CatalogUnavailable:
            return match
        return replace(match, imdb_id=work.imdb_id)


@dataclass(frozen=True, kw_only=True)
class DeliverWait:
    """Задача `wait_deliver`: перевірено всі роздачі — повідомлення про мови, де якість краща за надіслану."""

    uow: Callable[[], WaitlistUnitOfWork]
    searches: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    ids: IdGenerator
    profile: CurrentProfile
    space: SpaceLeft | None = None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Збій відправки в чат — повтор задачі; вдруге про ту саму перевірку не пишемо."""
        search_id = UUID(hex=str(payload["search_id"]))
        # Залишок — до замка запису: qBittorrent відповідає не миттєво.
        left, counted = (
            (None, False) if self.space is None else await self.space.for_search()
        )
        async with self.searches() as tx:
            record = await tx.searches.get(search_id)
        wait_id = None if record is None else record.wait_id
        if record is None or wait_id is None:
            return
        record = replace(
            record, space_left=left, space_counted=counted, trailers=0, notes=()
        )
        profile = await self.profile.current()
        async with self.uow() as tx:
            entry = await tx.waitlist.get(wait_id, for_update=True)
            # Інша перевірка тайтла чи вже готова: цей результат застарів.
            if entry is None or entry.checking != record.id:
                return
            if search_replies.is_checking(record):
                return
            places = search_replies.stream_places(record)
            found = {
                language: quality_of(
                    search_replies.quality_rank(record.rows[place]),
                    screener=record.rows[place].source == "cam",
                )
                for language, place in places.items()
            }
            legacy = (
                None
                if entry.notified is None
                else legacy_quality(entry.notified, profile.chain.prefer)
            )
            better = improved(
                found,
                entry.qualities,
                legacy,
            )
            if not better:
                await tx.waitlist.save(replace(entry, checking=None))
                await tx.commit()
                return
            layout = search_replies.build_layout(record, better)
            if not layout.buttons:
                await tx.waitlist.save(replace(entry, checking=None))
                await tx.commit()
                return
            offer = Offer(
                id=self.ids.new(),
                rows=tuple(record.rows[e.index] for e in layout.buttons),
                record=record,
            )
            offered = replies.offer(
                entry,
                offer.id.hex,
                [e.mark for e in layout.buttons],
                search_replies.layout_text(record, layout).split("\n"),
            )
            await self.messenger.send(replace(offered, mention=entry.user_id))
            await tx.waitlist.save(
                replace(
                    entry,
                    offer=offer,
                    checking=None,
                    qualities={**entry.qualities, **{k: found[k] for k in better}},
                )
            )
            await tx.commit()
