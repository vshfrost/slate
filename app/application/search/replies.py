"""Тексти пошуку. Підпис фото в Telegram — до 1024 символів, тож рядки короткі.

Посилань тут нема. Назву роздачі видача показує лише при сумнівному збігу; повна — у питанні про роздачу.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from application.chat.commands import FIND_BUTTON
from application.ports.messenger import (
    Button,
    OutgoingMessage,
    Subject,
    SubjectKind,
)
from application.ports.searches import SearchRecord, SearchRow
from application.search.language_picks import (
    Candidate,
    Group,
    heading,
    language_groups,
)
from domain.identity.access import Action
from domain.releases.file_check import Verdict
from domain.releases.quality_sort import is_wanted
from domain.releases.release_parse import ParsedRelease

PAGE_SIZE = 8
ROW_BUTTONS = 3  # ліміт клавіатури: кнопок у рядку
MAX_QUERY = 100
MAX_CAPTION = 950  # підпис фото з заголовком; ліміт Telegram 1024
MIN_NAME = 20  # коротше назва роздачі вже нічого не каже
ACCEPTED_TITLE = "🔎 Пошук"
OTHERS_BUTTON = "Інші варіанти"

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


def search_failed(
    query: str, reason: str, search_id: str | None = None
) -> OutgoingMessage:
    return OutgoingMessage(
        title=query_title(query), text=reason, subject=_subject(search_id)
    )


def _subject(search_id: str | None) -> Subject | None:
    return None if search_id is None else Subject(SubjectKind.SEARCH, search_id)


def search_expired() -> OutgoingMessage:
    return OutgoingMessage(
        title="Пошук застарів", text="Пошук застарів, повтори.", local=True
    )


def _release_title(number: int) -> str:
    return f"Роздача {number}"


def already_have(number: int, row: SearchRow) -> OutgoingMessage:
    """Роздача вже на стрімі чи в скачуваннях: дубля не додаємо."""
    return OutgoingMessage(
        title=_release_title(number),
        text="\n".join([row.owned, row.title, "Нічого додавати не треба."]),
        local=True,
    )


def already_adding(number: int) -> OutgoingMessage:
    return OutgoingMessage(
        title=_release_title(number),
        text="⏳ вже додається, чекай відповіді вище",
        local=True,
    )


def question(record: SearchRecord, number: int, row: SearchRow) -> OutgoingMessage:
    """Номер роздачі, яку рядок не радить: питаємо, що з нею робити."""
    if not is_checked(row):
        status = _SHORT_VERDICT[Verdict.UNKNOWN]
    else:
        status = " · ".join(part for part in (row.advice, *not_playable(row)) if part)
    args: dict[str, str | int] = {"search": record.id.hex, "n": number}
    buttons = (
        Button("▶️ Стрім", Action.STREAM, args),
        Button("⬇️ Скачати", Action.DOWNLOAD, args),
        Button("Ні", Action.PAGE, {"search": record.id.hex, "page": record.page}),
    )
    return OutgoingMessage(
        title=_release_title(number),
        text="\n".join([row.title, "", status, "Стрімити, скачати чи ні?"]),
        buttons=(buttons,),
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


def page_count(record: SearchRecord) -> int:
    """Сторінка 1 — вибір за мовами, далі — «Інші варіанти» по `PAGE_SIZE`."""
    return 1 + -(-len(build_layout(record).others) // PAGE_SIZE)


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


def _line(row: SearchRow) -> str:
    """Рядок «Інших варіантів»: якість із джерелом, вага, сідери, прапорець і порада."""
    seeders = "?" if row.seeders < 0 else str(row.seeders)
    words = (_RES.get(row.res, ""), "" if row.hdr == "SDR" else row.hdr)
    source = SOURCE.get(row.source, "")
    parts = [" ".join(w for w in (*words, source) if w) or "якість невідома"]
    parts += [size_text(row.size), f"👤{seeders}", "🇺🇦" if row.ua else ""]
    if is_checked(row):
        parts += [row.owned or row.advice, *not_playable(row)]
    else:
        parts += [row.owned, _SHORT_VERDICT[Verdict.UNKNOWN]]
    return " · ".join(part for part in parts if part)


STREAM_MARK, DOWNLOAD_MARK = "▶️", "⬇️"
NOT_PLAYABLE = (
    _SHORT_VERDICT[Verdict.SLOW],
    _SHORT_VERDICT[Verdict.BETTER_RELEASE],
)
MAX_PICKS = (
    12  # кнопок — до 5 рядків по 3; останній рядок лишається для «Інших варіантів»
)


_HDR_RANK = {"Dolby Vision": 3, "HDR10+": 2, "HDR10": 1}
_RES_RANK = {"2160p": 3, "1080p": 2, "720p": 1}
_SOURCE_RANK = {"remux": 2, "web-dl": 1}


def quality_rank(row: SearchRow) -> tuple[int, int, int]:
    return (
        _HDR_RANK.get(row.hdr, 0),
        _RES_RANK.get(row.res, 0),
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


def can_download(row: SearchRow) -> bool:
    """Перевірена, не 🔴, не AV1, влізе на диск."""
    return (
        is_checked(row)
        and row.on_disk
        and not row.advice.startswith("🔴")
        and row.check != _SHORT_VERDICT[Verdict.BETTER_RELEASE]
    )


def recommended(row: SearchRow) -> Action | None:
    """Що радить рядок: стрім чи скачування; `None` — не перевірена чи не годиться, спершу питання."""
    if _can_stream(row):
        return Action.STREAM
    slow = row.check == _SHORT_VERDICT[Verdict.SLOW]
    if can_download(row) and ("скачати" in row.advice or slow):
        return Action.DOWNLOAD
    return None


def _candidate(row: SearchRow, min_quality: str, screeners: bool) -> Candidate:
    """Лише перевірені, не нижчі за найнижчу якість; екранка — коли їх дозволено, і лише запасною."""
    wanted = is_wanted(row, min_quality, screeners)
    return Candidate(
        languages=tuple(row.langs.split()),
        quality=quality_rank(row),
        streamable=wanted and _can_stream(row),
        downloadable=wanted and can_download(row),
        screener=row.source == "cam",
    )


@dataclass(frozen=True, slots=True)
class Entry:
    number: int  # номер у видачі: на кнопці й у рядку
    index: int  # місце роздачі в `record.rows`
    mark: str  # ▶️ чи ⬇️; порожньо — «інші варіанти»


@dataclass(frozen=True, slots=True)
class Layout:
    groups: tuple[tuple[str, tuple[Entry, ...]], ...]  # (назва групи, рядки)
    others: tuple[Entry, ...]

    @property
    def picks(self) -> list[Entry]:
        return [entry for _, entries in self.groups for entry in entries]


def _trimmed(groups: list[Group]) -> list[Group]:
    """Не влізає в кнопки: спершу ⬇️ з кінця, далі мови з кінця."""

    def lines() -> int:
        return sum((g.stream is not None) + (g.download is not None) for g in groups)

    for i in reversed(range(len(groups))):
        if lines() > MAX_PICKS and groups[i].download is not None:
            groups[i] = replace(groups[i], download=None)
    while lines() > MAX_PICKS:
        groups.pop()
    return [g for g in groups if g.stream is not None or g.download is not None]


def build_layout(record: SearchRecord) -> Layout:
    groups = _trimmed(
        language_groups(
            [
                _candidate(row, record.min_quality, record.screeners)
                for row in record.rows
            ],
            record.languages,
        )
    )
    number = 0
    shown = []
    picked: set[int] = set()
    for group in groups:
        entries = []
        for index, mark in (
            (group.stream, STREAM_MARK),
            (group.download, DOWNLOAD_MARK),
        ):
            if index is None:
                continue
            number += 1
            picked.add(index)
            entries.append(Entry(number, index, mark))
        shown.append((heading(group.language, record.original), tuple(entries)))
    rest = [
        i for i, row in enumerate(record.rows) if i not in picked and not row.unwanted
    ]
    others = tuple(Entry(number + n, i, "") for n, i in enumerate(rest, 1))
    return Layout(tuple(shown), others)


def _joined(blocks: Sequence[Sequence[str]]) -> str:
    return "\n\n".join("\n".join(block) for block in blocks if block)


def _name(title: str, width: int) -> str:
    return title if len(title) <= width else title[: width - 1] + "…"


def _text(
    record: SearchRecord,
    layout: Layout,
    page: int,
    entries: Sequence[Entry],
    width: int | None,
) -> str:
    """Текст сторінки; `width` — скільки лишити від назви сумнівної роздачі (`None` — без назв)."""

    def line(entry: Entry) -> str:
        row = record.rows[entry.index]
        if entry.mark:
            tip = (
                row.advice.split(" ", 1)[1] if entry.mark == STREAM_MARK else "скачати"
            )
            text = f"{entry.number}. {screen_text(row)} · {entry.mark} {tip}"
        else:
            text = f"{entry.number}. {_line(row)}"
        return f"{text}\n{_name(row.title, width)}" if width and row.doubt else text

    tail = [f"трейлери: {record.trailers}"] if record.trailers else []
    tail += [f"⚠️ {note}" for note in record.notes]
    if page > 1:
        pages = f"Сторінка {page - 1} з {page_count(record) - 1} · інших {len(layout.others)}"
        return _joined(([line(e) for e in entries], [pages], tail))
    blocks = [[title, *(line(e) for e in group)] for title, group in layout.groups]
    if not blocks:
        blocks = [[nothing_shown(record)]]
    return _joined((*blocks, tail))


NO_LANGUAGE = "Роздач потрібними мовами нема."


def nothing_shown(record: SearchRecord) -> str:
    """Чому видача порожня: усе відсіяно за мовою, за твором чи нічого не знайдено."""
    if record.below or any(not row.unwanted for row in record.rows):
        return "Нічого придатного."
    if record.rows or record.foreign:
        return NO_LANGUAGE
    return "Не знайшов потрібного." if record.dropped else "Нічого не знайдено."


def results(record: SearchRecord, page: int) -> tuple[str, Keyboard]:
    """Текст і кнопки сторінки `page` (з 1): 1 — за мовами, далі — «Інші варіанти»."""
    layout = build_layout(record)
    page = min(max(page, 1), page_count(record))
    if page == 1:
        entries = layout.picks
    else:
        first = (page - 2) * PAGE_SIZE
        entries = list(layout.others[first : first + PAGE_SIZE])
    text = _text(record, layout, page, entries, None)
    doubtful = sum(record.rows[e.index].doubt for e in entries)
    if doubtful:
        # Місце, що лишилось у підписі, ділимо між назвами сумнівних роздач.
        room = MAX_CAPTION - len(results_title(record)) - len(text)
        text = _text(record, layout, page, entries, max(MIN_NAME, room // doubtful - 1))
    return text, _keyboard(record, layout, page, entries)


def _pick_action(entry: Entry, row: SearchRow) -> Action:
    """Номер ▶️ стрімить, ⬇️ скачує; в «Інших варіантах» — що радить рядок, а без поради — питання."""
    if entry.mark:
        return Action.STREAM if entry.mark == STREAM_MARK else Action.DOWNLOAD
    return recommended(row) or Action.PICK


def _keyboard(
    record: SearchRecord, layout: Layout, page: int, entries: Sequence[Entry]
) -> Keyboard:
    search = record.id.hex
    picks = [
        Button(
            str(e.number),
            _pick_action(e, record.rows[e.index]),
            {"search": search, "n": e.index + 1},
        )
        for e in entries
    ]
    keyboard = [
        tuple(picks[i : i + ROW_BUTTONS]) for i in range(0, len(picks), ROW_BUTTONS)
    ]
    if page == 1 and layout.others:
        keyboard.append(
            (Button(OTHERS_BUTTON, Action.PAGE, {"search": search, "page": 2}),)
        )
    elif page > 1:
        keyboard.append(
            tuple(
                Button(label, Action.PAGE, {"search": search, "page": target})
                for label, target in (("◀️", page - 1), ("▶️", page + 1))
                if 1 <= target <= page_count(record)
            )
        )
    keyboard.append((Button("⏳ Чекати", Action.WAIT, {"search": search}),))
    return tuple(keyboard)
