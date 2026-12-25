"""Планова перевірка листа очікування: задача на кожен тайтл.

Перевірка тайтла: пошук → файли ⭐, 📀 і 🟢 → повідомлення, лише коли якість строго краща за надіслану.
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
from application.ports.messenger import Messenger, MessengerUnavailable
from application.ports.searches import SearchRow, SearchUnitOfWork
from application.ports.waitlist import Offer, WaitEntry, WaitlistUnitOfWork
from application.search.check import CheckFile
from application.search.run import RunSearch
from application.settings.desk import CurrentSettings
from application.settings.profile import CurrentProfile, ViewProfile
from application.waitlist import replies
from domain.jobs.cron import daily
from domain.releases.chain_profile import ChainConfig
from domain.releases.file_check import Verdict
from domain.releases.release_parse import parse_release
from domain.releases.stream_title import WorkNames
from domain.waitlist.wait_picks import (
    BETTER_RELEASE,
    MAX_CHECKS,
    REMUX,
    STREAM_OK,
    Decision,
    FileVerdict,
    WaitPick,
    decide,
    next_checks,
    pick_line,
)

WAIT_SCAN_JOB = "wait_scan"
WAIT_CHECK_JOB = "wait_check"
# Перевірка триває хвилини й навантажує трекери й TorrServer: тайтли йдуть із паузою,
# щоб лист не зайняв усі місця воркера.
SPACING = timedelta(minutes=5)

_VERDICTS: Mapping[Verdict, FileVerdict] = {
    Verdict.STREAM_OK: STREAM_OK,
    Verdict.SLOW: REMUX,
    Verdict.BETTER_RELEASE: BETTER_RELEASE,
}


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
class CheckWaiting:
    uow: Callable[[], WaitlistUnitOfWork]
    search: RunSearch
    check_file: CheckFile
    messenger: Messenger
    ids: IdGenerator
    profile: CurrentProfile
    # Нечитна роздача: сюди йде рядок для логу.
    warn: Callable[[str], None] = lambda _: None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Збій Prowlarr чи чату — повтор задачі; непрочитаний файл — пробує інші роздачі."""
        entry_id = UUID(hex=str(payload["wait_id"]))
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        if entry is None:
            return
        profile = await self.profile.current()
        chain = profile.chain
        rows = await self._search(entry)
        decision = await self._decide(entry, rows, profile)
        if decision is None or not decision.notify or decision.key is None:
            return
        await self._notify(entry, rows, decision, decision.key, chain)

    async def _search(self, entry: WaitEntry) -> list[SearchRow]:
        """Той самий пошук двома мовами, що й із чату; фільм — з роком."""
        query = entry.en or entry.ua
        year = entry.year if entry.kind == "movie" else None
        match = await self._match(entry)
        found = await self.search.collect(
            query if year is None else f"{query} {year}",
            match,
            title=query,
            year=year,
        )
        return list(found.rows)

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

    async def _decide(
        self, entry: WaitEntry, rows: list[SearchRow], profile: ViewProfile
    ) -> Decision | None:
        """Перевіряє файли й вирішує; `None` — жоден файл не вдалося перевірити."""
        checked: dict[str, FileVerdict] = {}
        unread = False
        for _ in range(MAX_CHECKS):
            picks = _picks(entry, rows)
            todo = next_checks(
                picks, checked, entry.season, profile.min_quality, profile.screeners
            )
            if not todo:
                break
            index = int(todo[0])
            check = await self.check_file.execute(rows[index])
            # Нечитна роздача стає непотрібною (`unwanted`): її не перевіряють і не пропонують.
            rows[index] = await self.check_file.apply(rows[index], check)
            if check.analysis.verdict is Verdict.UNKNOWN:
                unread = True
                self.warn(
                    f"Лист, «{entry.name}»: файл роздачі не перевірено — {check.reason}"
                )
                continue
            checked[todo[0]] = _VERDICTS[check.analysis.verdict]
        # Ліміт вичерпано самими нечитними: роздачу, якої не перевіряли, натомість не шлемо.
        if unread and not checked:
            return None
        return decide(
            _picks(entry, rows),
            profile.chain,
            None if entry.notified is None else list(entry.notified),
            entry.season,
            checked,
            profile.min_quality,
            profile.screeners,
        )

    async def _notify(
        self,
        entry: WaitEntry,
        rows: list[SearchRow],
        decision: Decision,
        key: list[int],
        chain: ChainConfig,
    ) -> None:
        offer = Offer(
            id=self.ids.new(),
            rows=tuple(rows[int(pick.id)] for _, pick in decision.offers),
        )
        # Пропозиція в записі до відправки: натиснути можуть одразу.
        if not await self._update(entry.id, offer=offer):
            return
        names = WorkNames(entry.ua, entry.en)
        offered = replies.offer(
            entry,
            offer.id.hex,
            [icon for icon, _ in decision.offers],
            [
                # Сумнівну роздачу називаємо як є, а не твором із листа.
                pick_line(p, icon, None if rows[int(p.id)].doubt else names, chain)
                for icon, p in decision.offers
            ],
        )
        try:
            await self.messenger.send(replace(offered, mention=entry.user_id))
        except MessengerUnavailable:
            # Нового повідомлення нема: кнопки попереднього мають працювати далі.
            await self._update(entry.id, offer=entry.offer)
            raise
        await self._update(entry.id, offer=offer, notified=tuple(key))

    async def _update(
        self,
        entry_id: UUID,
        *,
        offer: Offer | None,
        notified: tuple[int, ...] | None = None,
    ) -> bool:
        """`False` — тайтл прибрали, поки йшла перевірка."""
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id, for_update=True)
            if entry is None:
                return False
            await tx.waitlist.save(
                replace(entry, offer=offer, notified=notified or entry.notified)
            )
            await tx.commit()
        return True


def _picks(entry: WaitEntry, rows: list[SearchRow]) -> list[WaitPick]:
    """Рядки видачі для правил листа; id — номер рядка. Без мови зі списку — нема."""
    return [
        WaitPick(
            id=str(index),
            title=row.title,
            year="" if entry.year is None else str(entry.year),
            release=parse_release(row.title, row.indexer),
            advice=row.advice,
            seeders=None if row.seeders < 0 else row.seeders,
            lang="UA" if row.ua else "без UA",
            size=row.size,
        )
        for index, row in enumerate(rows)
        if not row.unwanted
    ]


@dataclass(frozen=True, kw_only=True)
class WaitSearch:
    """Задача `wait_check`: пошук для запису листа, перевірки роздач далі йдуть задачами пошуку."""

    uow: Callable[[], WaitlistUnitOfWork]
    searches: Callable[[], SearchUnitOfWork]
    search: RunSearch
    clock: Clock
    ids: IdGenerator

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class DeliverWait:
    """Задача `wait_deliver`: перевірено всі роздачі — повідомлення про знайдене."""

    uow: Callable[[], WaitlistUnitOfWork]
    searches: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    ids: IdGenerator
    profile: CurrentProfile
    space: SpaceLeft | None = None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError
