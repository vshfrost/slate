"""Тексти пошуку. Підпис фото в Telegram — до 1024 символів, тож рядки короткі.

Посилань тут нема. Назву роздачі видача показує лише при сумнівному збігу; повна — на картці та у висновку перевірки.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from application.chat.commands import FIND_BUTTON
from application.ports.messenger import Button, OutgoingMessage
from application.ports.searches import SearchRecord, SearchRow
from application.search.language_picks import (
    Candidate,
    Group,
    heading,
    language_groups,
)
from domain.identity.access import Action
from domain.releases.file_check import Track, Verdict
from domain.releases.quality_sort import is_quality
from domain.releases.release_parse import ParsedRelease
from domain.viewing.advisor import bitrate_mbps

PAGE_SIZE = 8
ROW_BUTTONS = 3  # notificator: не більше 3 кнопок у рядку
MAX_QUERY = 100
MAX_REPORT = 3500  # повідомлення Telegram — до 4096 символів разом із заголовком
MAX_CAPTION = 950  # підпис фото з заголовком; ліміт Telegram 1024
MIN_NAME = 20  # коротше назва роздачі вже нічого не каже
ACCEPTED_TITLE = "🔎 Пошук"
OTHERS_BUTTON = "Інші варіанти"

_RES = {"2160p": "4K", "1080p": "1080p", "720p": "720p"}
_SOURCE = {
    "remux": "Remux",
    "web-dl": "WEB-DL",
    "webrip": "WEBRip",
    "bdrip": "BDRip",
    "hdtv": "HDTV",
    "cam": "екранка",
}

if TYPE_CHECKING:
    from application.search.check import FileCheck

type Keyboard = tuple[tuple[Button, ...], ...]


def short(query: str) -> str:
    return query if len(query) <= MAX_QUERY else query[: MAX_QUERY - 1] + "…"


def accepted(query: str) -> OutgoingMessage:
    # Після відповіді на «Що шукати?» саме це повідомлення повертає кнопку, прибрану запитанням.
    return OutgoingMessage(
        title=ACCEPTED_TITLE,
        text=f"Зрозумів, шукаю {short(query)}",
        keyboard_button=FIND_BUTTON,
    )


def search_failed(query: str, reason: str) -> OutgoingMessage:
    return OutgoingMessage(title=query_title(query), text=reason)


def search_expired() -> OutgoingMessage:
    return OutgoingMessage(title="Пошук застарів", text="Пошук застарів, повтори.")


def _release_title(number: int) -> str:
    return f"Роздача {number}"


def release_card(record: SearchRecord, number: int, row: SearchRow) -> OutgoingMessage:
    seeders = "?" if row.seeders < 0 else str(row.seeders)
    facts = [
        f"Роздільність: {_RES.get(row.res, 'невідома')}",
        f"Джерело: {_SOURCE.get(row.source, 'невідоме')}",
        f"На екрані: {row.hdr}",
        f"Вага: {size_text(row.size)}",
        f"Сідери: {seeders}",
        "Українська доріжка: 🇺🇦" if row.ua else "",
        f"Порада: {row.advice}" if _checked(row) else "",
        row.owned,
        f"Перевірка: {row.check}" if row.check else "",
        row.dv_note,
    ]
    args: dict[str, str | int] = {"search": record.id.hex, "n": number}
    buttons = tuple(
        Button(label, action, args)
        for label, action in (
            ("🔎 Перевірити", Action.CHECK),
            ("▶️ Стрім", Action.STREAM),
            ("⬇️ Скачати", Action.DOWNLOAD),
        )
    )
    return OutgoingMessage(
        title=_release_title(number),
        text=_cut("\n".join([row.title, "", *(f for f in facts if f)])),
        buttons=(buttons,),
    )


def checking(number: int) -> OutgoingMessage:
    return OutgoingMessage(
        title=_release_title(number), text="🔎 перевіряю файл, до хвилини …"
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
_VERDICT = {
    Verdict.STREAM_OK: "✅ стрім ок",
    Verdict.SLOW: "⚠️ стрім гальмуватиме: краще скачати",
    Verdict.BETTER_RELEASE: "⛔ краще взяти іншу роздачу",
}


def short_verdict(verdict: Verdict) -> str:
    return _SHORT_VERDICT[verdict]


def _checked(row: SearchRow) -> bool:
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


def _tracks(prefix: str, tracks: tuple[Track, ...], *, spoken: bool = True) -> str:
    """`spoken` — доріжка з мовою (звук, субтитри): без тега вона «мова невідома»."""
    items = "; ".join(
        f"#{t.index} {t.codec} "
        + ("мова невідома" if spoken and t.language == "und" else t.language)
        + (f" «{t.title}»" if t.title else "")
        for t in tracks
    )
    return f"{prefix}: {items}" if items else ""


def _cut(text: str) -> str:
    return text if len(text) <= MAX_REPORT else text[: MAX_REPORT - 1] + "…"


def _number(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0").replace(".", ",")


def _duration_line(check: FileCheck) -> str:
    """«Тривалість: 2 год 45 хв · бітрейт 25,4 Мбіт/с» за перевіреним файлом."""
    seconds = check.analysis.duration
    if not seconds:
        return ""
    hours, minutes = divmod(round(seconds / 60), 60)
    length = f"{hours} год {minutes} хв" if hours else f"{minutes} хв"
    bitrate = bitrate_mbps(check.file_bytes or 0, seconds / 60)
    rate = "" if bitrate is None else f" · бітрейт {_number(bitrate)} Мбіт/с"
    return f"Тривалість: {length}{rate}"


def check_report(row: SearchRow, check: FileCheck) -> str:
    """Повний висновок перевірки файлу."""
    analysis = check.analysis
    if analysis.verdict is Verdict.UNKNOWN:
        lines = [
            f"❔ не вдалося перевірити: {check.reason}",
            f"Порада (без перевірки файлу): {row.advice}",
        ]
    else:
        lines = [
            _VERDICT[analysis.verdict],
            *(f"• {problem}" for problem in analysis.problems),
            row.dv_note or f"Екран покаже: {row.hdr}",
            _duration_line(check),
            ""
            if check.measured_mbps is None
            else f"Виміряна швидкість: {_number(check.measured_mbps)} Мбіт/с",
            f"Порада: {row.advice}",
            row.owned,
            _tracks("Відео", analysis.video, spoken=False),
            _tracks("Аудіо", analysis.audio),
            _tracks("Субтитри", analysis.subtitles),
        ]
    if check.left_behind:
        lines.append("⚠️ тимчасовий торент не вдалося прибрати з TorrServer")
    return _cut("\n".join([row.title, "", *(line for line in lines if line)]))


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
    return 1 + -(-len(_layout(record).others) // PAGE_SIZE)


def quality(res: str, hdr: str, source: str) -> str:
    """«4K Dolby Vision · WEB-DL» — для історії переглянутого."""
    screen = " ".join(w for w in (_RES.get(res, ""), "" if hdr == "SDR" else hdr) if w)
    return " · ".join(p for p in (screen, _SOURCE.get(source, "")) if p)


def _screen(row: SearchRow) -> str:
    """Якість на екрані: «4K Dolby Vision», «1080p»."""
    screen = "" if row.hdr == "SDR" else row.hdr
    return (
        " ".join(w for w in (_RES.get(row.res, ""), screen) if w) or "якість невідома"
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
    source = _SOURCE.get(row.source, "")
    parts = [" ".join(w for w in (*words, source) if w) or "якість невідома"]
    parts += [size_text(row.size), f"👤{seeders}", "🇺🇦" if row.ua else ""]
    if _checked(row):
        parts.append(row.owned or row.advice)
    else:
        parts += [row.owned, _SHORT_VERDICT[Verdict.UNKNOWN]]
    return " · ".join(part for part in parts if part)


_STREAM, _DOWNLOAD = "▶️", "⬇️"
_NOT_PLAYABLE = (
    _SHORT_VERDICT[Verdict.SLOW],
    _SHORT_VERDICT[Verdict.BETTER_RELEASE],
)
MAX_PICKS = (
    12  # кнопок — до 5 рядків по 3; останній рядок лишається для «Інших варіантів»
)


_HDR_RANK = {"Dolby Vision": 3, "HDR10+": 2, "HDR10": 1}
_RES_RANK = {"2160p": 3, "1080p": 2, "720p": 1}
_SOURCE_RANK = {"remux": 2, "web-dl": 1}


def _quality(row: SearchRow) -> tuple[int, int, int]:
    return (
        _HDR_RANK.get(row.hdr, 0),
        _RES_RANK.get(row.res, 0),
        _SOURCE_RANK.get(row.source, 0),
    )


def _candidate(row: SearchRow) -> Candidate:
    """Лише якісні (≥1080p, не екранка) й перевірені. Стрім: 🟢/🟡, файл не гальмує. Скачування: не 🔴, не AV1, влізе."""
    checked = _checked(row) and is_quality(row)
    advice = row.advice
    return Candidate(
        languages=tuple(row.langs.split()),
        quality=_quality(row),
        streamable=checked
        and advice.startswith(("🟢", "🟡"))
        and "скачати" not in advice
        and row.check not in _NOT_PLAYABLE,
        downloadable=checked
        and row.on_disk
        and not advice.startswith("🔴")
        and row.check != _SHORT_VERDICT[Verdict.BETTER_RELEASE],
    )


@dataclass(frozen=True, slots=True)
class _Entry:
    number: int  # номер у видачі: на кнопці й у рядку
    index: int  # місце роздачі в `record.rows`
    mark: str  # ▶️ чи ⬇️; порожньо — «інші варіанти»


@dataclass(frozen=True, slots=True)
class _Layout:
    groups: tuple[tuple[str, tuple[_Entry, ...]], ...]  # (назва групи, рядки)
    others: tuple[_Entry, ...]

    @property
    def picks(self) -> list[_Entry]:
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


def _layout(record: SearchRecord) -> _Layout:
    groups = _trimmed(language_groups([_candidate(row) for row in record.rows]))
    number = 0
    shown = []
    picked: set[int] = set()
    for group in groups:
        entries = []
        for index, mark in ((group.stream, _STREAM), (group.download, _DOWNLOAD)):
            if index is None:
                continue
            number += 1
            picked.add(index)
            entries.append(_Entry(number, index, mark))
        shown.append((heading(group.language), tuple(entries)))
    rest = [i for i in range(len(record.rows)) if i not in picked]
    others = tuple(_Entry(number + n, i, "") for n, i in enumerate(rest, 1))
    return _Layout(tuple(shown), others)


def _joined(blocks: Sequence[Sequence[str]]) -> str:
    return "\n\n".join("\n".join(block) for block in blocks if block)


def _name(title: str, width: int) -> str:
    return title if len(title) <= width else title[: width - 1] + "…"


def _text(
    record: SearchRecord,
    layout: _Layout,
    page: int,
    entries: Sequence[_Entry],
    width: int | None,
) -> str:
    """Текст сторінки; `width` — скільки лишити від назви сумнівної роздачі (`None` — без назв)."""

    def line(entry: _Entry) -> str:
        row = record.rows[entry.index]
        if entry.mark:
            tip = row.advice.split(" ", 1)[1] if entry.mark == _STREAM else "скачати"
            text = f"{entry.number}. {_screen(row)} · {entry.mark} {tip}"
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
        blocks = [[_nothing(record)]]
    return _joined((*blocks, tail))


def _nothing(record: SearchRecord) -> str:
    if record.rows:
        return "Нічого придатного."
    return "Не знайшов потрібного." if record.dropped else "Нічого не знайдено."


def results(record: SearchRecord, page: int) -> tuple[str, Keyboard]:
    """Текст і кнопки сторінки `page` (з 1): 1 — за мовами, далі — «Інші варіанти»."""
    layout = _layout(record)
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


def _keyboard(
    record: SearchRecord, layout: _Layout, page: int, entries: Sequence[_Entry]
) -> Keyboard:
    search = record.id.hex
    picks = [
        Button(str(e.number), Action.PICK, {"search": search, "n": e.index + 1})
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
    if page == 1 and not layout.groups:
        keyboard.append((Button("⏳ Чекати", Action.WAIT, {"search": search}),))
    return tuple(keyboard)
