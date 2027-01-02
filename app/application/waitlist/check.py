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
from application.one_version import StateUnknown
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.media import CatalogUnavailable, IndexUnavailable, TitleMatch
from application.ports.messenger import Messenger
from application.ports.searches import (
    SEARCH_TTL,
    SearchRecord,
    SearchRow,
    SearchUnitOfWork,
)
from application.ports.viewing import Version
from application.ports.waitlist import Auto, Offer, WaitEntry, WaitlistUnitOfWork
from application.search import replies as search_replies
from application.search.language_picks import canonical, heading
from application.search.run import RunSearch
from application.settings.desk import CurrentSettings
from application.settings.profile import CurrentProfile
from application.waitlist import check_job, replies
from application.waitlist.auto import AutoAdd
from application.waitlist.choice import Pick, narrow, others, ranked
from domain.identity.ids import UserId
from domain.jobs.cron import daily
from domain.waitlist.conditions import needs_language
from domain.waitlist.wait_picks import (
    Quality,
    improved,
    in_season,
    legacy_quality,
    quality_of,
)

WAIT_SCAN_JOB = "wait_scan"
WAIT_CHECK_JOB = (
    check_job.WAIT_CHECK_JOB
)  # задача перевірки запису: її вид і дані — в `check_job`
check_payload = check_job.check_payload
# Перевірка триває хвилини й навантажує трекери й TorrServer: тайтли йдуть із паузою,
# щоб лист не зайняв усі місця воркера.
SPACING = timedelta(minutes=5)
NO_LANGUAGE = "Жодної мови запису нема в налаштуваннях: вибери мову"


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
                check_payload(entry),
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
        if entry is None or entry.stage == "adding":
            # Роздачу додають: нова перевірка не потрібна, доки вона не додана.
            return
        running = await self._running(entry)
        if running is not None:
            # Перезапуск міг урвати постановку перевірок: ключі задач не дають їх задвоїти.
            await self.search.enqueue_checks(running, author)
            return
        profile = await self.search.profile.current()
        if needs_language(entry.conditions, profile.languages):
            # Без мови нема що шукати: людині кажемо чому, а не мовчимо.
            await self._note(entry.id, NO_LANGUAGE)
            return
        match = await self._match(entry)
        query = entry.en or entry.ua
        year = entry.year if entry.kind == "movie" else None
        try:
            found = await self.search.collect(
                query if year is None else f"{query} {year}",
                match,
                title=query,
                year=year,
                wanted=entry.conditions,
            )
        except IndexUnavailable as error:
            # Причина лишається в записі, а задача повторюється: це не «нічого не знайдено».
            await self._note(entry.id, str(error))
            raise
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
        if await self._start(entry.id, record.id, entry.version):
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

    async def _start(self, entry_id: UUID, search_id: UUID, version: int) -> bool:
        """`False` — тайтл прибрали чи його умови змінили, поки йшов пошук: цей результат уже не потрібен."""
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id, for_update=True)
            if entry is None or entry.version != version:
                return False
            await tx.waitlist.save(replace(entry, checking=search_id, check_error=""))
            await tx.commit()
        return True

    async def _note(self, entry_id: UUID, error: str) -> None:
        """Причина, чому перевірка не вдалася; `checked_at` лишається: перевірки не було."""
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id, for_update=True)
            if entry is None:
                return
            await tx.waitlist.save(replace(entry, check_error=error))
            await tx.commit()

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
    auto: AutoAdd | None = None  # без нього лист лише пропонує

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
            # Перевірка завершена, що б із нею далі не було: час видно людині, помилка попередньої знята.
            checked = replace(
                entry,
                checking=None,
                checked_at=record.finished_at or record.created_at,
                check_error="",
            )
            # Лише роздачі за умовами запису: решту відсіяно, у виборі їх нема.
            record = narrow(record, entry.conditions)
            places = search_replies.stream_places(record)
            found = {
                language: quality_of(
                    search_replies.quality_rank(record.rows[place]),
                    screener=record.rows[place].source == "cam",
                )
                for language, place in places.items()
            }
            if await self._auto_add(tx, entry, checked, record, left):
                return
            picks = ranked(record, entry.conditions)
            chosen = next(iter(picks), None)
            found_all = found
            if not entry.conditions.auto_add:
                # Одна найкраща людині, якість перед способом; інші варіанти — рядком під нею.
                found = {} if chosen is None else _quality_of_pick(record, chosen)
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
                await tx.waitlist.save(checked)
                await tx.commit()
                return
            layout = search_replies.build_layout(record, better)
            if not layout.buttons:
                await tx.waitlist.save(checked)
                await tx.commit()
                return
            offer = Offer(
                id=self.ids.new(),
                rows=tuple(record.rows[e.index] for e in layout.buttons),
                record=record,
            )
            lines = search_replies.layout_text(record, layout).split("\n")
            if not entry.conditions.auto_add and chosen is not None:
                more = others(record, picks, chosen.index)
                if more:
                    lines += ["", more]
            offered = replies.offer(
                entry, offer.id.hex, [e.mark for e in layout.buttons], lines
            )
            await self.messenger.send(replace(offered, mention=entry.user_id))
            # Автододавання вимкнене: згадані мови теж записуємо, щоб їх повтор не відновлював повідомлення.
            told = (
                {k: found[k] for k in better}
                if entry.conditions.auto_add
                else found_all
            )
            await tx.waitlist.save(
                replace(
                    checked,
                    offer=offer,
                    qualities={**entry.qualities, **told},
                )
            )
            await tx.commit()

    @staticmethod
    async def _busy(auto: AutoAdd, versions: list[Version]) -> bool:
        """Файл активної версії зараз дивляться чи це невідомо (Jellyfin, `.strm` чи qBittorrent мовчать)."""
        try:
            return await auto.playing(versions)
        except StateUnknown:
            return True

    async def _auto_add(
        self,
        tx: WaitlistUnitOfWork,
        entry: WaitEntry,
        checked: WaitEntry,
        record: SearchRecord,
        left: int | None,
    ) -> bool:
        """Автододавання: найкраща роздача, коли активної версії ще нема, а коли є — заміна, якщо роздача краща.

        `True` — перевірку закрито тут. `False` — автододавання вимкнене чи запис без автора: краща роздача лише пропонується.
        """
        if (
            self.auto is None
            or not entry.conditions.auto_add
            or entry.user_id is None  # без автора нікому приписати додавання
        ):
            return False
        try:
            versions = (
                [] if entry.stage == "adding" else await self.auto.versions(entry)
            )
        except StateUnknown:
            versions = None  # qBittorrent мовчить: чи є версія, невідомо
        if entry.stage == "adding" or versions is None:
            # Ще йде додавання, поставлене раніше, чи стан невідомий: нічого не додаємо й не міняємо.
            await tx.waitlist.save(checked)
            await tx.commit()
            return True
        refused = set(entry.auto.refused) if entry.auto is not None else set()
        # Місце тут не рахуємо: роздачу, що не влізла, треба помітити, а не мовчки обійти.
        picks = [
            pick
            for pick in ranked(replace(record, space_left=None), entry.conditions)
            if record.rows[pick.index].link not in refused
        ]
        # Якість перед способом: кращою за наявну версію може бути лише роздача, яка її перевершує.
        candidates = (
            self.auto.better_than(entry, record, picks, versions) if versions else picks
        )
        chosen, blocked = None, None
        for pick in candidates:
            row = record.rows[pick.index]
            if pick.stream or left is None or row.size <= left:
                chosen = pick
                break
            blocked = blocked or pick
        told = entry.auto.no_space if entry.auto is not None else ""
        blocked_link = "" if blocked is None else record.rows[blocked.index].link
        if blocked_link != told:
            # Місце зʼявилось — пам'ять про брак скинуто, наступний брак знову сповістить.
            base = entry.auto or Auto(state="waiting")
            checked = replace(checked, auto=replace(base, no_space=blocked_link))
        if chosen is None:
            # Додавати нічого; краща роздача не влазить — про це одне сповіщення.
            if blocked is None:
                await tx.waitlist.save(checked)
                await tx.commit()
            else:
                row = record.rows[blocked.index]
                missing = row.size - (left or 0)
                await self._no_space_only(tx, entry, checked, row=row, missing=missing)
            return True
        if versions and await self._busy(self.auto, versions):
            # Версію зараз дивляться чи Jellyfin мовчить: заміна чекає наступної перевірки, стара лишається.
            await tx.waitlist.save(checked)
            await tx.commit()
            return True
        row = record.rows[chosen.index]
        if blocked is not None and blocked_link != told:
            await self.messenger.send(
                replies.no_space(entry, _added_text(record, chosen, blocked, left))
            )
        # Задача ставиться до коміту, під замком запису: її результат чекатиме на цей коміт.
        started = await self.auto.start(
            entry,
            record,
            chosen,
            entry.user_id,
            others=len(picks) - 1,
            replaces=versions,
            no_space=blocked_link,
        )
        quality = quality_of(
            search_replies.quality_rank(row), screener=row.source == "cam"
        )
        await tx.waitlist.save(
            replace(
                checked,
                auto=started,
                qualities={**entry.qualities, chosen.language: quality},
            )
        )
        await tx.commit()
        return True

    async def _no_space_only(
        self,
        tx: WaitlistUnitOfWork,
        entry: WaitEntry,
        checked: WaitEntry,
        *,
        row: SearchRow,
        missing: int,
    ) -> None:
        """Краща роздача не влазить, а додати нічого: запис у помилці, сповіщення про брак місця один раз."""
        left = row.size - missing
        text = (
            f"Бракує місця: потрібно {search_replies.size_text(row.size)}, "
            f"доступно {search_replies.left_text(left)}, "
            f"бракує {search_replies.size_text(missing)}"
        )
        told = entry.auto.no_space if entry.auto is not None else ""
        if told != row.link:
            shown = search_replies.screen_text(row)
            gap = search_replies.size_text(missing)
            await self.messenger.send(
                replies.no_space(entry, f"Є {shown}, бракує {gap}")
            )
        refused = entry.auto.refused if entry.auto is not None else ()
        failed = Auto(
            state="error", error=text, refused=tuple(refused), no_space=row.link
        )
        await tx.waitlist.save(replace(checked, auto=failed))
        await tx.commit()


def _quality_of_pick(record: SearchRecord, pick: Pick) -> dict[str, Quality]:
    row = record.rows[pick.index]
    return {
        pick.language: quality_of(
            search_replies.quality_rank(row), screener=row.source == "cam"
        )
    }


def _added_text(
    record: SearchRecord, chosen: Pick, blocked: Pick, left: int | None
) -> str:
    """«Додано 1080p українською. Є 4K, бракує 12 ГБ»."""
    shown = search_replies.screen_text(record.rows[chosen.index])
    language = heading(canonical(chosen.language) or chosen.language, record.original)
    missing = record.rows[blocked.index].size - (left or 0)
    return (
        f"Додано {shown} {language[:1].lower() + language[1:]}. "
        f"Є {search_replies.screen_text(record.rows[blocked.index])}, "
        f"бракує {search_replies.size_text(missing)}"
    )
