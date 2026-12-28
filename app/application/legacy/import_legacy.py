"""Перенесення даних старого агента в базу однією транзакцією.

Id записів виводяться з їхнього вмісту, тож повторний запуск нічого не дублює.
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, tzinfo
from uuid import NAMESPACE_URL, UUID, uuid5

from application.board.wall import Entries
from application.legacy.old_works import OldWorks
from application.ports.legacy import (
    WORK_MAP,
    LegacyData,
    LegacyDataError,
    LegacyMapping,
    LegacySeries,
    LegacyUnitOfWork,
    LegacyView,
    LegacyWait,
)
from application.ports.media import TitleCatalog
from application.ports.series import SeriesWatch
from application.ports.viewing import View
from application.ports.waitlist import WaitEntry
from domain.identity.ids import UserId
from domain.identity.user import ChatUserId
from domain.releases.library import library_name, release_year
from domain.releases.seasons import season_of
from domain.releases.stream_title import WorkNames
from domain.search.releases import other_language
from domain.series.updates import plain_title
from domain.settings.values import LANGUAGES
from domain.works.work import WorkFacts

# Мови, якими шукав старий агент; стають мовами пошуку, коли власного списку в базі ще нема.
LEGACY_LANGUAGES = ["uk", "ru", "en", "es"]
_NAMESPACE = uuid5(NAMESPACE_URL, "slate:torrserver-agent")


@dataclass(frozen=True, slots=True)
class Tally:
    added: int = 0
    present: int = 0  # уже були в базі


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportReport:
    views: Tally
    series: Tally
    waiting: Tally
    samples: Tally
    skipped: Sequence[str]  # що не вдалося перенести й чому
    linked: int  # записів, яким дописано твір і постер
    unlinked: Sequence[str]  # записи без певного збігу в каталозі
    left_out: Sequence[str]  # записи, позначені «не переносити»
    unused: Sequence[str]  # відповідності, яким не знайшлося запису


@dataclass(frozen=True, kw_only=True)
class ImportLegacy:
    uow: Callable[[], LegacyUnitOfWork]
    catalog: TitleCatalog
    zone: tzinfo
    old_works: OldWorks

    async def execute(
        self,
        data: LegacyData,
        users: Mapping[str, ChatUserId],
        waitlist_owner: str | None = None,
        author: UserId | None = None,
    ) -> ImportReport:
        """`users` — імʼя старого агента → людина чату; решта шукаються за імʼям у чаті.

        `waitlist_owner` — автор перенесеного листа: старий агент його не зберігав.

        `author` — slate без Telegram (людей чату нема): усі записи, і лист очікування також, належать йому;
        `users` і `waitlist_owner` тоді не потрібні.

        `data.mapping` — відповідності «запис → твір»: сильніші за пошук за назвою.

        `CatalogUnavailable` і `LegacyDataError` лишають базу без змін.
        """
        if data.waiting and not waitlist_owner and author is None:
            raise LegacyDataError(
                "не знаю, хто додав старий лист очікування: "
                "додай --waitlist-owner <ім'я>"
            )
        skipped: list[str] = []
        # Каталог назв — до транзакції: мережа не тримає її відкритою.
        waiting = await self._waiting(data.waiting, skipped)
        works = await self._mapped_works(data.mapping)
        chosen, unused = _matched(data.views, data.mapping)
        ids = _view_ids(data.views)
        pinned = {
            record_id: works[entry.number]
            for record_id, entry in zip(ids, chosen, strict=True)
            if entry is not None and entry.work is not None
        }
        found = await self.old_works.resolve(
            [
                self._view_title(view)
                for view, entry in zip(data.views, chosen, strict=True)
                if entry is None
            ],
            pinned,
        )
        kept, left_out = [], []
        for view, record_id, entry in zip(data.views, ids, chosen, strict=True):
            if entry is not None and entry.work is None:
                left_out.append(self._view_title(view))
            else:
                kept.append((record_id, view))
        async with self.uow() as tx:
            if waiting and (author is not None or waitlist_owner):
                owner = (
                    author
                    if author is not None
                    else await _owner(tx, str(waitlist_owner), users)
                )
                waiting = [replace(entry, user_id=owner) for entry in waiting]
            views, notes = await self._views(tx, kept, users, author)
            series = await self._series(tx, data.series, skipped)
            added = _tally([await tx.waitlist.add(e) for e in waiting])
            samples = await self._samples(tx, data)
            await tx.settings.add_missing({LANGUAGES: LEGACY_LANGUAGES})
            # Після записів історії: перенесені й наявні без твору доповнюються разом.
            linked = await self.old_works.link(tx, found, pinned)
            # Після твору: від нього залежить, якому тайтлу належить запис.
            await _title_notes(tx, notes)
            await tx.commit()
        report = ImportReport(
            views=views,
            series=series,
            waiting=added,
            samples=samples,
            skipped=skipped,
            linked=linked.records,
            unlinked=linked.unlinked,
            left_out=list(dict.fromkeys(left_out)),
            unused=[_mapping_name(entry) for entry in unused],
        )
        for work in linked.works.values():
            await self.old_works.works.queue_poster(work)
        return report

    @staticmethod
    def _view_title(view: LegacyView) -> str:
        if view.year and view.year not in view.title:
            return f"{view.title} ({view.year})"
        return view.title

    def _midnight(self, day: date) -> datetime:
        return datetime(day.year, day.month, day.day, tzinfo=self.zone)

    async def _mapped_works(
        self, mapping: Sequence[LegacyMapping]
    ) -> dict[int, WorkFacts]:
        """Твори відповідностей за їхнім номером; id, якого каталог не знає, — помилка."""
        known: dict[tuple[str, int], WorkFacts | None] = {}
        works = {}
        for entry in mapping:
            if entry.work is None:
                continue
            kind, tmdb_id = entry.work
            if entry.work not in known:
                known[entry.work] = await self.old_works.by_id(kind, tmdb_id)
            facts = known[entry.work]
            if facts is None:
                what = "фільму" if kind == "movie" else "серіалу"
                raise LegacyDataError(
                    f"{WORK_MAP}: запис {entry.number}: "
                    f"каталог не знає {what} з id {tmdb_id}"
                )
            works[entry.number] = facts
        return works

    async def _views(
        self,
        tx: LegacyUnitOfWork,
        records: Sequence[tuple[UUID, LegacyView]],
        users: Mapping[str, ChatUserId],
        author: UserId | None,
    ) -> tuple[Tally, dict[UUID, str]]:
        """Лічильник і нотатки перенесених записів за їхнім id."""
        views = [view for _, view in records]
        people = (
            {view.who: author for view in views}
            if author is not None
            else await _people(tx, views, users)
        )
        per_day: Counter[date] = Counter()
        added = []
        notes: dict[UUID, str] = {}
        for record_id, view in records:
            record = View(
                id=record_id,
                user_id=people[view.who],
                title=self._view_title(view),
                quality=view.quality,
                tracker=view.tracker,
                info_hash="",
                # У файлі лише дата: секунди зберігають порядок записів дня.
                watched_at=self._midnight(view.day)
                + timedelta(seconds=per_day[view.day]),
                downloaded=view.downloaded,
                note=view.note,
                original_title=view.title,
                release_size=view.size,
                seeders=view.seeders,
                audio_languages=view.languages or None,
            )
            added.append(await tx.viewing.add_view(record))
            if not added[-1]:
                await tx.viewing.complete_view(record)
            notes[record.id] = view.note
            per_day[view.day] += 1
        return _tally(added), notes

    async def _series(
        self,
        tx: LegacyUnitOfWork,
        series: Sequence[LegacySeries],
        skipped: list[str],
    ) -> Tally:
        added = []
        # Роздача вже в історії (перенесена чи додана в slate): прибране в slate стеження не повертається.
        in_history = {
            a.info_hash.lower() for a in await tx.wall.additions() if a.info_hash
        }
        for old in series:
            title = plain_title(old.title)
            if not old.torrent_url:
                skipped.append(f"серіал «{title}»: нема лінку на .torrent топіка")
                continue
            watch = SeriesWatch(
                id=legacy_id("series", old.info_hash),
                info_hash=old.info_hash,
                release_title=title,
                torrent_url=old.torrent_url,
                name=library_name(WorkNames("", ""), title),
                year=release_year(title),
                season=season_of(title),
                have=old.have,
                total=old.total,
                added_at=self._midnight(old.added),
                changed_at=self._midnight(old.changed),
                checked_at=None if old.checked is None else self._midnight(old.checked),
                dead_at=None if old.dead is None else self._midnight(old.dead),
            )
            # slate міг уже замінити роздачу (інший hash) чи сам почати стежити.
            known = watch.info_hash in in_history or any(
                other.id == watch.id
                or other.info_hash == watch.info_hash
                or (other.name, other.year, other.season)
                == (watch.name, watch.year, watch.season)
                for other in await tx.series.everything()
            )
            if not known:
                await tx.series.add(watch)
            added.append(not known)
        return _tally(added)

    async def _waiting(
        self, waiting: Sequence[LegacyWait], skipped: list[str]
    ) -> list[WaitEntry]:
        """Старий агент не зберігав id твору: знаходимо його в каталозі назв за назвою, типом і роком."""
        entries = []
        for old in waiting:
            kind = "tv" if old.series else "movie"
            match = await self.catalog.find(
                old.title, old.year, other_language(old.title)
            )
            work = None
            if match is not None and match.kind == kind:
                work = await self.catalog.details(match)
            if (
                match is None
                or work is None
                or (old.year and work.year and old.year != work.year)
            ):
                year = f" ({old.year})" if old.year else ""
                skipped.append(
                    f"лист очікування: {old.title}{year} — Каталог не знайшов цей твір"
                )
                continue
            entries.append(
                WaitEntry(
                    id=legacy_id("wait", old.id),
                    kind=match.kind,
                    tmdb_id=match.tmdb_id,
                    ua=work.ua,
                    en=work.en or ("" if work.ua else match.title),
                    year=work.year,
                    season=old.season,
                    added_at=self._midnight(old.added),
                    notified=old.notified,
                )
            )
        return entries

    async def _samples(self, tx: LegacyUnitOfWork, data: LegacyData) -> Tally:
        seen: Counter[str] = Counter()
        added = []
        for old in data.samples:
            key = f"{old.measured_at.isoformat()}|{old.sample}"
            seen[key] += 1
            added.append(
                await tx.viewing.add_sample(
                    legacy_id("speed", key, seen[key]), old.sample, old.measured_at
                )
            )
        return _tally(added)


def _view_ids(views: Sequence[LegacyView]) -> list[UUID]:
    """Id записів історії: однакові рядки різняться порядковим номером."""
    seen: Counter[str] = Counter()
    ids = []
    for view in views:
        seen[view.identity] += 1
        ids.append(legacy_id("view", view.identity, seen[view.identity]))
    return ids


def _matched(
    views: Sequence[LegacyView], mapping: Sequence[LegacyMapping]
) -> tuple[list[LegacyMapping | None], list[LegacyMapping]]:
    """Відповідність кожного запису (з датою сильніша за загальну) й відповідності без запису."""
    index = {(e.title, e.year, e.day): e for e in mapping}
    chosen = []
    used: set[int] = set()
    for view in views:
        dated = index.get((view.title, view.year, view.day))
        general = index.get((view.title, view.year, None))
        chosen.append(dated or general)
        used.update(e.number for e in (dated, general) if e is not None)
    return chosen, [e for e in mapping if e.number not in used]


def _mapping_name(entry: LegacyMapping) -> str:
    year = f" ({entry.year})" if entry.year else ""
    day = f" за {entry.day.isoformat()}" if entry.day else ""
    return f"{entry.title}{year}{day}"


async def _title_notes(tx: LegacyUnitOfWork, notes: Mapping[UUID, str]) -> None:
    """Нотатка тайтла — різні нотатки його перенесених записів від старішої до новішої; наявну не чіпає."""
    entries = Entries(await tx.wall.works())
    texts: dict[str, dict[str, None]] = {}  # ключ тайтла → нотатки без повторів
    for addition in sorted(await tx.wall.additions(), key=lambda a: a.added_at):
        if note := notes.get(addition.view_id):
            key = entries.of(addition.work_id, addition.title, None, release=True).key
            texts.setdefault(key, {})[note] = None
    for key, found in texts.items():
        # Ревізія 0 — лише коли нотатки ще не писали.
        await tx.notes.put(key, "\n\n".join(found), revision=0)


async def _people(
    tx: LegacyUnitOfWork,
    views: Sequence[LegacyView],
    users: Mapping[str, ChatUserId],
) -> dict[str, UserId]:
    people: dict[str, UserId] = {}
    unknown = []
    for who in dict.fromkeys(view.who for view in views):
        if not who:
            people[who] = UserId(legacy_id("nobody"))
            continue
        chat_user_id = users.get(who)
        user = (
            await tx.users.find_by_name(who)
            if chat_user_id is None
            else await tx.users.find_by_chat_user_id(chat_user_id)
        )
        if user is not None:
            people[who] = user.id
        elif chat_user_id is None:
            unknown.append(f"--user {who}=<id в чаті>")
        else:
            unknown.append(f"людини з id {chat_user_id} нема в slate ({who})")
    if unknown:
        raise LegacyDataError(
            "не знаю, чиї записи в історії переглянутого: " + "; ".join(unknown)
        )
    return people


async def _owner(
    tx: LegacyUnitOfWork, who: str, users: Mapping[str, ChatUserId]
) -> UserId:
    chat_user_id = users.get(who)
    user = (
        await tx.users.find_by_name(who)
        if chat_user_id is None
        else await tx.users.find_by_chat_user_id(chat_user_id)
    )
    if user is None:
        raise LegacyDataError(
            f"--waitlist-owner: людину «{who}» не знайдено в slate; "
            f"якщо імʼя в чаті інше, додай --user {who}=<id в чаті>"
        )
    return user.id


def legacy_id(*parts: object) -> UUID:
    return uuid5(_NAMESPACE, "\n".join(str(part) for part in parts))


def _tally(added: Sequence[bool]) -> Tally:
    return Tally(added=sum(added), present=len(added) - sum(added))
