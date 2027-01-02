"""Тексти пошуку. Підпис фото в Telegram — до 1024 символів, тож рядки короткі.

Посилань тут нема. Назву роздачі видача показує лише при сумнівному збігу; повна — у питанні про роздачу.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace

from application.chat.commands import FIND_BUTTON
from application.ports.messenger import (
    BlockKind,
    Button,
    CardBlock,
    OutgoingMessage,
    Subject,
    SubjectKind,
)
from application.ports.searches import SearchRecord, SearchRow
from application.search.language_picks import (
    Candidate,
    Group,
    canonical,
    heading,
    language_groups,
)
from domain.identity.access import Action
from domain.identity.ids import UserId
from domain.releases.file_check import Verdict
from domain.releases.quality_sort import is_quality, is_wanted
from domain.releases.release_parse import ParsedRelease
from domain.search.check_order import stream_estimate
from domain.search.studio import studio_of
from domain.search.title_languages import listed_languages
from domain.settings.values import short_language

ROW_BUTTONS = 3  # ліміт клавіатури: кнопок у рядку
MAX_QUERY = 100
MAX_CAPTION = 950  # підпис фото з заголовком; ліміт Telegram 1024
STUDIO_WIDTH = 24  # довга назва студії обрізається
# Знаків студій у заголовках усіх груп разом; решта студій у видачу не йде (підпис Telegram ≤ 1024).
STUDIO_BUDGET = 200
MIN_NAME = 20  # коротше назва роздачі вже нічого не каже
ACCEPTED_TITLE = "🔎 Пошук"

_RES = {"2160p": "4K", "1080p": "1080p", "720p": "720p"}
SOURCE = {
    "remux": "Remux",
    "web-dl": "WEB-DL",
    "webrip": "WEBRip",
    "bdrip": "BDRip",
    "hdtv": "HDTV",
    "cam": "екранка",
}

type Keyboard = tuple[tuple[Button, ...], ...]


def short(query: str) -> str:
    return query if len(query) <= MAX_QUERY else query[: MAX_QUERY - 1] + "…"


def accepted(query: str, search_id: str | None = None) -> OutgoingMessage:
    # Після відповіді на «Що шукати?» саме це повідомлення повертає кнопку, прибрану запитанням.
    return OutgoingMessage(
        title=ACCEPTED_TITLE,
        text=f"Зрозумів, шукаю {short(query)}",
        keyboard_button=FIND_BUTTON,
        subject=_subject(search_id),
    )


PROGRESS_DONE = "Результат нижче"
PROGRESS_FAILED = "Пошук не вдався"


def progress(query: str, text: str) -> OutgoingMessage:
    """Хід пошуку окремим повідомленням без кнопки під полем вводу: Telegram править лише такі."""
    return OutgoingMessage(title=f"⏳ {short(query)}", text=text, local=True)


def search_failed(
    query: str,
    reason: str,
    search_id: str | None = None,
    mention: UserId | None = None,
) -> OutgoingMessage:
    return OutgoingMessage(
        title=query_title(query),
        text=reason,
        subject=_subject(search_id),
        mention=mention,
    )


def search_done(record: SearchRecord, reply_to: str) -> OutgoingMessage:
    """Пошук завершено після проміжного результату: Telegram сповіщає про нове повідомлення, а не про правку."""
    name = short(record.query)
    return OutgoingMessage(
        title=f"✅ {name}",
        text=f"пошук «{name}» завершено",
        mention=record.user_id,
        reply_to=reply_to,
    )


def _subject(search_id: str | None) -> Subject | None:
    return None if search_id is None else Subject(SubjectKind.SEARCH, search_id)


def search_expired() -> OutgoingMessage:
    return OutgoingMessage(
        title="Пошук застарів", text="Пошук застарів, повтори.", local=True
    )


def _release_title(number: int) -> str:
    return f"Роздача {number}"


def already_have(row: SearchRow) -> OutgoingMessage:
    """Роздача вже на стрімі чи в скачуваннях: дубля не додаємо."""
    return OutgoingMessage(
        title=screen_text(row),
        text="\n".join([row.owned, row.title, "Нічого додавати не треба."]),
        local=True,
    )


def already_adding(number: int) -> OutgoingMessage:
    return OutgoingMessage(
        title=_release_title(number),
        text="⏳ вже додається, чекай відповіді вище",
        local=True,
    )


def downloading(number: int) -> OutgoingMessage:
    return OutgoingMessage(
        title=_release_title(number), text="⏳ додаю на скачування …"
    )


_SHORT_VERDICT = {
    Verdict.STREAM_OK: "✅ стрім ок",
    Verdict.SLOW: "⚠️ гальмуватиме",
    Verdict.BETTER_RELEASE: "⛔ інша роздача",
    Verdict.UNKNOWN: "❔ не вдалося перевірити",
}


def short_verdict(verdict: Verdict) -> str:
    return _SHORT_VERDICT[verdict]


def not_playable(row: SearchRow) -> tuple[str, ...]:
    """Висновок перевірки, через який стрім не радимо; порожньо — файл у порядку."""
    return (row.check,) if row.check in NOT_PLAYABLE else ()


def is_checked(row: SearchRow) -> bool:
    """Чи прочитано файл: лише такій роздачі можна вірити як придатній."""
    return row.check not in ("", _SHORT_VERDICT[Verdict.UNKNOWN])


def dv_note(named: ParsedRelease, found: str, *, was: str, now: str) -> str:
    if named.dv_profile is None:
        title = "у назві профілю нема"
    else:
        inferred = " (припущено)" if named.dv_profile_inferred else ""
        title = f"у назві {named.dv_profile}{inferred}"
    before = f" (за назвою було б {was})" if now != was else ""
    return f"Dolby Vision: {title}, у файлі {found}; екран покаже {now}{before}"


def results_title(record: SearchRecord) -> str:
    """«🔎 Дюна: Частина друга (2024)» — назва й рік із каталогу, інакше запит."""
    if not record.title:
        return query_title(record.query)
    year = f" ({record.year})" if record.year else ""
    return f"🔎 {short(record.title)}{year}"


def query_title(query: str) -> str:
    return f"🔎 {short(query)}"


def quality(res: str, hdr: str, source: str) -> str:
    """«4K Dolby Vision · WEB-DL» — для історії переглянутого."""
    screen = " ".join(w for w in (_RES.get(res, ""), "" if hdr == "SDR" else hdr) if w)
    return " · ".join(p for p in (screen, SOURCE.get(source, "")) if p)


def screen_text(row: SearchRow) -> str:
    """Якість на екрані: «4K Dolby Vision», «1080p»."""
    screen = "" if row.hdr == "SDR" else row.hdr
    cam = SOURCE["cam"] if row.source == "cam" else ""
    return (
        " ".join(w for w in (_RES.get(row.res, ""), screen, cam) if w)
        or "якість невідома"
    )


def size_text(size: int) -> str:
    if size <= 0:
        return "? ГБ"
    gigabytes = f"{size / 1024**3:.1f}".removesuffix(".0")
    return f"{gigabytes.replace('.', ',')} ГБ"


STREAM_MARK, DOWNLOAD_MARK = "▶️", "⬇️"
NOT_PLAYABLE = (
    _SHORT_VERDICT[Verdict.SLOW],
    _SHORT_VERDICT[Verdict.BETTER_RELEASE],
)
MAX_PICKS = 12  # кнопок — до 4 рядків по 3; останній рядок лишається для «⏳ Чекати»


_HDR_RANK = {"Dolby Vision": 3, "HDR10+": 2, "HDR10": 1}
_RES_RANK = {"2160p": 3, "1080p": 2, "720p": 1}
_SOURCE_RANK = {"remux": 2, "web-dl": 1}
_4K = "2160p"


def quality_rank(row: SearchRow) -> tuple[int, int, int]:
    """Що більше, то якісніше: роздільність, далі HDR, далі джерело."""
    return (
        _RES_RANK.get(row.res, 0),
        _HDR_RANK.get(row.hdr, 0),
        _SOURCE_RANK.get(row.source, 0),
    )


def _can_stream(row: SearchRow) -> bool:
    """Перевірена, порада 🟢/🟡, файл не гальмує."""
    advice = row.advice
    return (
        is_checked(row)
        and advice.startswith(("🟢", "🟡"))
        and "скачати" not in advice
        and row.check not in NOT_PLAYABLE
    )


def usable(record: SearchRecord, row: SearchRow) -> tuple[bool, bool]:
    """(для стріму, для скачування): чи годиться перевірений рядок для кожного з двох.

    Найнижчу якість не рахує (її лист бере з умов запису); відсіяний рядок не годиться ні для чого.
    """
    if row.unwanted:
        return False, False
    return _can_stream(row), can_download(row, record.space_left)


def left_text(size: int) -> str:
    """Залишок місця: від'ємний і нуль — «0 ГБ»."""
    return size_text(size) if size > 0 else "0 ГБ"


def _fits(row: SearchRow, left: int | None) -> bool:
    """Влізе на диск; `left` — залишок місця, `None` — ще не рахували: лише ліміт."""
    return row.on_disk and (left is None or row.size <= 0 or row.size <= left)


def can_download(row: SearchRow, left: int | None = None) -> bool:
    """Перевірена, не 🔴, не AV1, влізе в залишок місця."""
    return (
        is_checked(row)
        and _fits(row, left)
        and not row.advice.startswith("🔴")
        and row.check != _SHORT_VERDICT[Verdict.BETTER_RELEASE]
    )


def _too_big(row: SearchRow, left: int | None) -> bool:
    """Перевірена й придатна, та не влізає в залишок: лише через це її не пропонують."""
    return (
        left is not None
        and is_checked(row)
        and not _fits(row, left)
        and (not row.advice.startswith("🔴") or "(не влізе)" in row.advice)
        and row.check != _SHORT_VERDICT[Verdict.BETTER_RELEASE]
    )


def oversized(record: SearchRecord, row: SearchRow) -> bool:
    """Перевірена й придатна, та не влізає в залишок місця запису пошуку."""
    return _too_big(row, record.space_left)


def recommended(row: SearchRow) -> Action | None:
    """Що радить рядок: стрім чи скачування; `None` — не перевірена чи не годиться, спершу питання."""
    if _can_stream(row):
        return Action.STREAM
    slow = row.check == _SHORT_VERDICT[Verdict.SLOW]
    if can_download(row) and ("скачати" in row.advice or slow):
        return Action.DOWNLOAD
    return None


def _candidate(record: SearchRecord, row: SearchRow) -> Candidate:
    """Лише перевірені, не нижчі за найнижчу якість; екранка — коли їх дозволено, і лише запасною."""
    wanted = is_wanted(row, record.min_quality, record.screeners) and not row.unwanted
    left = record.space_left
    return Candidate(
        languages=tuple(row.langs.split()),
        quality=quality_rank(row),
        streamable=wanted and _can_stream(row),
        downloadable=wanted and can_download(row, left),
        screener=row.source == "cam",
        oversized=wanted and _too_big(row, left),
    )


@dataclass(frozen=True, slots=True)
class Entry:
    number: int  # номер у видачі: на кнопці й у рядку
    index: int  # місце роздачі в `record.rows`
    mark: str  # ▶️ чи ⬇️


@dataclass(frozen=True, slots=True)
class Layout:
    groups: tuple[tuple[str, tuple[Entry, ...]], ...]  # (назва групи, рядки)
    # Роздача, що не влазить, для рядка про місце в кожній групі; `None` — рядка нема.
    tight: tuple[int | None, ...] = ()
    # Для кожної групи: усі 4K мови перевірено, а для стріму жодної нема.
    no_4k: tuple[bool, ...] = ()
    # «Найкраще для скачування», якого нема в жодній групі: окремий рядок з кнопкою.
    best: Entry | None = None

    @property
    def picks(self) -> list[Entry]:
        """Рядки груп за мовами."""
        return [entry for _, entries in self.groups for entry in entries]

    @property
    def buttons(self) -> list[Entry]:
        """Усе, що має кнопку: рядки груп і «найкраще для скачування»."""
        return self.picks if self.best is None else [*self.picks, self.best]


UNKNOWN_HEADING = "Мови невідомі"
UNKNOWN = "unknown"


def _unknown_mark(record: SearchRecord, row: SearchRow) -> str | None:
    """Чим можна взяти версію з невідомими мовами: ▶️, якщо стрім придатний, ⬇️, якщо влізе; інакше нічим."""
    if _can_stream(row):
        return STREAM_MARK
    if (
        _fits(row, record.space_left)
        and not row.advice.startswith("🔴")
        and row.check != _SHORT_VERDICT[Verdict.BETTER_RELEASE]
    ):
        return DOWNLOAD_MARK
    return None


def unknown_pick(record: SearchRecord) -> Entry | None:
    """Найякісніша версія з невідомими мовами для окремої групи наприкінці; номер проставляє видача."""
    best: tuple[tuple[int, int, int], int, str] | None = None
    for index, row in enumerate(record.rows):
        mark = _unknown_mark(record, row)
        if (
            row.language_state == UNKNOWN
            and not row.unwanted
            and row.check
            and row.source != "cam"
            and is_wanted(row, record.min_quality, record.screeners)
            and mark is not None
            and (best is None or quality_rank(row) > best[0])
        ):
            best = (quality_rank(row), index, mark)
    return None if best is None else Entry(0, best[1], best[2])


def best_download_index(record: SearchRecord) -> int | None:
    """Найякісніша роздача з порадою «скачати», що влізе в залишок місця, серед усіх мов.

    Версію з невідомими мовами не радимо.
    """
    best: int | None = None
    for index, row in enumerate(record.rows):
        if (
            row.unwanted
            or row.language_state == UNKNOWN
            or not (
                "скачати" in row.advice
                and is_quality(row, record.min_quality)
                and is_checked(row)
                and can_download(row, record.space_left)
            )
        ):
            continue
        if best is None or quality_rank(row) > quality_rank(record.rows[best]):
            best = index
    return best


def _trimmed(groups: list[Group], room: int = MAX_PICKS) -> list[Group]:
    """Не влізає в кнопки (`room`): спершу ⬇️ з кінця, далі мови з кінця."""

    def lines() -> int:
        return sum((g.stream is not None) + (g.download is not None) for g in groups)

    for i in reversed(range(len(groups))):
        if lines() > room and groups[i].download is not None:
            groups[i] = replace(groups[i], download=None)
    while lines() > room:
        groups.pop()
    return [
        g
        for g in groups
        if g.stream is not None or g.download is not None or g.oversized is not None
    ]


def _shown_groups(record: SearchRecord, room: int) -> list[Group]:
    return _trimmed(
        language_groups(
            [_candidate(record, row) for row in record.rows], record.languages
        ),
        room,
    )


def _picked(groups: Sequence[Group]) -> set[int | None]:
    return {i for g in groups for i in (g.stream, g.download)}


def _studios(
    rows: Sequence[SearchRow], language: str, budget: int
) -> tuple[list[str], int]:
    """Студії з назв доріжок цієї мови у показаних роздачах групи й залишок бюджету знаків."""
    found: dict[str, None] = {}
    for row in rows:
        for track in () if row.file is None else row.file.audio:
            if track.language is None or canonical(track.language) != language:
                continue
            if (name := studio_of(track.title)) is not None:
                found[_name(name, STUDIO_WIDTH)] = None
    shown = []
    for name in found:
        if len(name) + 2 > budget:
            break
        shown.append(name)
        budget -= len(name) + 2
    return shown, budget


def build_layout(record: SearchRecord, only: Collection[str] | None = None) -> Layout:
    """Групи видачі; `only` — лише ці мови (короткі коди) і без «найкращого для скачування» (лист очікування)."""
    # Версії з невідомими мовами лист очікування не бере: автододавання їх не додає.
    unknown = None if only is not None else unknown_pick(record)
    room = MAX_PICKS - (unknown is not None)
    groups = _shown_groups(record, room)
    best = None if only is not None else best_download_index(record)
    if best is not None and best not in _picked(groups):
        # Рядок «найкраще для скачування» теж має кнопку: лишаємо їй місце.
        groups = _shown_groups(record, room - 1)
    if only is not None:
        groups = [g for g in groups if short_language(g.language) in only]
    outside = best is not None and best not in _picked(groups)
    number = 0
    budget = STUDIO_BUDGET
    shown = []
    for group in groups:
        entries = []
        for index, mark in (
            (group.stream, STREAM_MARK),
            (group.download, DOWNLOAD_MARK),
        ):
            if index is None:
                continue
            number += 1
            entries.append(Entry(number, index, mark))
        studios, budget = _studios(
            [record.rows[i] for i in (group.stream, group.download) if i is not None],
            group.language,
            budget,
        )
        shown.append(
            (
                " · ".join(
                    (heading(group.language, record.original), ", ".join(studios))
                )
                if studios
                else heading(group.language, record.original),
                tuple(entries),
            )
        )
    tight = [group.oversized for group in groups]
    no_4k = [_no_4k_stream(record, group) for group in groups]
    if unknown is not None:
        # Мови невідомі — окрема група наприкінці.
        number += 1
        shown.append((UNKNOWN_HEADING, (Entry(number, unknown.index, unknown.mark),)))
        tight.append(None)
        no_4k.append(False)
    return Layout(
        tuple(shown),
        tuple(tight),
        tuple(no_4k),
        Entry(number + 1, best, DOWNLOAD_MARK)
        if outside and best is not None
        else None,
    )


NO_4K_STREAM = "4K для стріму нема"
BEST_DOWNLOAD = "найкраще для скачування"


def _no_4k_stream(record: SearchRecord, group: Group) -> bool:
    """Усі 4K мови перевірено, є принаймні одна, а ▶️ у 4K нема.

    Коли краща роздача не влазить, про неї вже каже рядок про місце.
    """
    language = short_language(group.language)
    if language is None or group.oversized is not None:
        return False
    if group.stream is not None and record.rows[group.stream].res == _4K:
        return False
    if any(row.res == _4K for row in _pending(record, language)):
        return False
    return any(
        row.res == _4K
        and row.source != "cam"
        and is_checked(row)
        and row.check != _SHORT_VERDICT[Verdict.BETTER_RELEASE]
        and is_wanted(row, record.min_quality, record.screeners)
        and language in {short_language(code) for code in row.langs.split()}
        for row in record.rows
    )


def _pending(record: SearchRecord, language: str) -> list[SearchRow]:
    """Неперевірені роздачі, що можуть бути мовою: мову названо чи назва не називає жодної зі списку.

    Назва лише з чужими мовами теж годиться: мови вирішує файл.
    """
    return [
        row
        for row in record.rows
        if not row.check
        and is_wanted(row, record.min_quality, record.screeners)
        and (
            not (named := listed_languages(row.title, record.languages))
            or language in named
        )
    ]


def _closed(record: SearchRecord) -> set[str]:
    """Мови зі списку, для яких кращого ▶️ вже не буде.

    ▶️ — 4K: кращою вважається лише неперевірена 4K з вищим HDR, яка за оцінкою потягне стрім
    чи оцінки нема. ▶️ нижчої роздільності: будь-яка неперевірена якісніша. Екранка як ▶️ — ще не остаточно.
    Мова без ▶️ закрита, коли перевіряти для неї вже нічого.
    """
    groups = language_groups(
        [_candidate(record, row) for row in record.rows], record.languages
    )
    picked = {
        short_language(group.language): record.rows[group.stream]
        for group in groups
        if group.stream is not None
    }
    closed = set()
    for language in record.languages:
        waiting = _pending(record, language)
        stream = picked.get(language)
        if stream is None:
            better = waiting
        elif stream.source == "cam":
            continue
        elif stream.res == _4K:
            hdr = quality_rank(stream)[1]
            better = [
                row
                for row in waiting
                if row.res == _4K
                and quality_rank(row)[1] > hdr
                and stream_estimate(row.advice) is not False
            ]
        else:
            better = [
                row for row in waiting if quality_rank(row) > quality_rank(stream)
            ]
        if not better:
            closed.add(language)
    return closed


def streams_in_4k(record: SearchRecord) -> set[str]:
    """Мови зі списку, що мають ▶️ у 4K."""
    groups = language_groups(
        [_candidate(record, row) for row in record.rows], record.languages
    )
    return {
        code
        for group in groups
        if group.stream is not None
        and record.rows[group.stream].res == _4K
        and (code := short_language(group.language)) is not None
    }


def stream_places(record: SearchRecord) -> dict[str, int]:
    """Мова зі списку (короткий код) → місце її ▶️ в `record.rows`; мови без ▶️ тут нема."""
    groups = language_groups(
        [_candidate(record, row) for row in record.rows], record.languages
    )
    return {
        code: group.stream
        for group in groups
        if group.stream is not None
        and (code := short_language(group.language)) is not None
    }


def is_settled(record: SearchRecord) -> bool:
    """Кожна мова зі списку закрита: кращого вже не буде, решту роздач можна не перевіряти."""
    return bool(record.languages) and _closed(record) == set(record.languages)


def unneeded_rows(record: SearchRecord) -> set[int]:
    """Місця неперевірених роздач, яких перевіряти вже не треба.

    Усі, коли закрито всі мови; інакше — де названо лише закриті мови.
    """
    if not record.languages:
        return set()
    closed = _closed(record)
    everything = closed == set(record.languages)
    return {
        index
        for index, row in enumerate(record.rows)
        if not row.check
        and (
            everything
            or (
                (named := listed_languages(row.title, record.languages))
                and set(named) <= closed
            )
        )
    }


def _joined(blocks: Sequence[Sequence[str]]) -> str:
    return "\n\n".join("\n".join(block) for block in blocks if block)


def _name(title: str, width: int) -> str:
    return title if len(title) <= width else title[: width - 1] + "…"


def _text(record: SearchRecord, layout: Layout, width: int | None) -> str:
    """Текст видачі; `width` — скільки лишити від назви сумнівної роздачі (`None` — без назв)."""

    def line(entry: Entry) -> str:
        row = record.rows[entry.index]
        if entry is layout.best:
            tip = BEST_DOWNLOAD
        else:
            tip = (
                row.advice.split(" ", 1)[1] if entry.mark == STREAM_MARK else "скачати"
            )
        text = f"{entry.number}. {screen_text(row)} · {entry.mark} {tip}"
        return f"{text}\n{_name(row.title, width)}" if width and row.doubt else text

    tail = [f"трейлери: {record.trailers}"] if record.trailers else []
    tail += [f"⚠️ {note}" for note in record.notes]
    if is_checking(record):
        tail.append(CHECKING)

    def tight(index: int | None) -> list[str]:
        return [] if index is None else [space_line(record, record.rows[index])]

    def no_4k(missing: bool) -> list[str]:
        return [NO_4K_STREAM] if missing else []

    blocks = [
        [title, *(line(e) for e in group), *no_4k(missing), *tight(index)]
        for (title, group), index, missing in zip(
            layout.groups, layout.tight, layout.no_4k, strict=True
        )
    ]
    if layout.best is not None:
        blocks.append([line(layout.best)])
    if not blocks:
        blocks = [[nothing_shown(record)]]
    return _joined((*blocks, tail))


def space_line(record: SearchRecord, row: SearchRow) -> str:
    """Краща роздача мови не влазить: її якість, розмір і скільки місця лишилося (чи ліміт, коли залишок невідомий)."""
    left = record.space_left or 0
    tail = (
        f"лишилося {left_text(left)}"
        if record.space_counted
        else f"ліміт {size_text(left)}"
    )
    return f"Є {screen_text(row)}, {size_text(row.size)} — бракує місця: {tail}"


NO_LANGUAGE = "Роздач потрібними мовами нема."
CHECKING = "⏳ Перевірка триває"


def is_checking(record: SearchRecord) -> bool:
    """Чи є ще роздачі, яких не перевірено: видача ще може змінитися."""
    return any(not row.check for row in record.rows)


def nothing_shown(record: SearchRecord) -> str:
    """Чому видача порожня: усе відсіяно за мовою, за твором чи нічого не знайдено."""
    if record.below or any(not row.unwanted for row in record.rows):
        return "Нічого придатного."
    if record.rows or record.foreign:
        return NO_LANGUAGE
    return "Не знайшов потрібного." if record.dropped else "Нічого не знайдено."


def results(record: SearchRecord) -> tuple[str, Keyboard]:
    """Текст і кнопки видачі: лише групи за мовами; решту роздач не показуємо."""
    layout = build_layout(record)
    return layout_text(record, layout), _keyboard(record, layout.buttons)


def layout_text(record: SearchRecord, layout: Layout) -> str:
    """Текст групи за мовами; назви сумнівних роздач ділять місце, що лишилось у підписі."""
    text = _text(record, layout, None)
    doubtful = sum(record.rows[e.index].doubt for e in layout.buttons)
    if doubtful:
        room = MAX_CAPTION - len(results_title(record)) - len(text)
        text = _text(record, layout, max(MIN_NAME, room // doubtful - 1))
    return text


def _keyboard(record: SearchRecord, entries: Sequence[Entry]) -> Keyboard:
    search = record.id.hex
    picks = [
        Button(
            str(e.number),
            Action.STREAM if e.mark == STREAM_MARK else Action.DOWNLOAD,
            {"search": search, "n": e.index + 1},
        )
        for e in entries
    ]
    keyboard = [
        tuple(picks[i : i + ROW_BUTTONS]) for i in range(0, len(picks), ROW_BUTTONS)
    ]
    keyboard.append((Button("⏳ Чекати", Action.WAIT, {"search": search}),))
    return tuple(keyboard)


DOWNLOAD_HEADING = "Найкраще для скачування"
OR_HEADING = "Або"
_WHOLE_GB = 10  # від цього розміру на кнопці гігабайти без десяткових


def _short_screen(row: SearchRow) -> str:
    """Якість для кнопки: «4K DV»; у тексті лишається повна назва."""
    return screen_text(row).replace("Dolby Vision", "DV")


def _button_size(size: int) -> str:
    if size >= _WHOLE_GB * 1024**3:
        return f"{round(size / 1024**3)} ГБ"
    return size_text(size)


def _card_button(record: SearchRecord, entry: Entry) -> Button:
    row = record.rows[entry.index]
    args: dict[str, str | int] = {"search": record.id.hex, "n": entry.index + 1}
    if entry.mark == STREAM_MARK:
        tip = row.advice.split(" ", 1)[1]
        text = f"{_short_screen(row)} · {STREAM_MARK} {tip}"
        return Button(text, Action.STREAM, args, primary=True)
    text = f"{_short_screen(row)} · {DOWNLOAD_MARK} {_button_size(row.size)}"
    return Button(text, Action.DOWNLOAD, args)


def _card_blocks(record: SearchRecord, layout: Layout) -> list[CardBlock]:
    blocks: list[CardBlock] = []

    def text(value: str) -> None:
        blocks.append(CardBlock(BlockKind.TEXT, value))

    def doubtful_name(entry: Entry) -> None:
        row = record.rows[entry.index]
        if row.doubt:
            text(f"{entry.mark} {_name(row.title, 120)}")

    for (title, entries), index, missing in zip(
        layout.groups, layout.tight, layout.no_4k, strict=True
    ):
        blocks.append(CardBlock(BlockKind.HEADING, title))
        if entries:
            buttons = tuple(_card_button(record, e) for e in entries)
            blocks.append(CardBlock(BlockKind.BUTTONS, buttons=buttons))
        for entry in entries:
            doubtful_name(entry)
        if missing:
            text(NO_4K_STREAM)
        if index is not None:
            text(space_line(record, record.rows[index]))
    if (best := layout.best) is not None:
        blocks.append(CardBlock(BlockKind.HEADING, DOWNLOAD_HEADING))
        button = _card_button(record, best)
        blocks.append(CardBlock(BlockKind.BUTTONS, buttons=(button,)))
        doubtful_name(best)
    if not blocks:
        text(nothing_shown(record))
    return blocks


def results_card(record: SearchRecord) -> tuple[CardBlock, ...]:
    """Картка видачі для Telegram: за кожною мовою її кнопки, а не номери в тексті."""
    layout = build_layout(record)
    blocks = _card_blocks(record, layout)
    if record.trailers:
        blocks.append(CardBlock(BlockKind.TEXT, f"трейлери: {record.trailers}"))
    blocks += [CardBlock(BlockKind.TEXT, f"⚠️ {note}") for note in record.notes]
    if is_checking(record):
        blocks.append(CardBlock(BlockKind.TEXT, CHECKING))
    if layout.groups or layout.best is not None:
        blocks.append(CardBlock(BlockKind.HEADING, OR_HEADING))
    wait = Button("⏳ Чекати", Action.WAIT, {"search": record.id.hex})
    blocks.append(CardBlock(BlockKind.BUTTONS, buttons=(wait,)))
    return tuple(blocks)
