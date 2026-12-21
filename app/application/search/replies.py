"""Тексти пошуку. Підпис фото в Telegram — до 1024 символів, тож рядки короткі.

Посилань тут нема. Назву роздачі видача показує лише при сумнівному збігу; повна — на картці та у висновку перевірки.
"""

from typing import TYPE_CHECKING

from application.chat.commands import FIND_BUTTON
from application.ports.messenger import Button, OutgoingMessage
from application.ports.searches import SearchRecord, SearchRow
from domain.identity.access import Action
from domain.releases.file_check import Track, Verdict
from domain.releases.quality_sort import best_picks, is_quality
from domain.releases.release_parse import ParsedRelease
from domain.viewing.advisor import bitrate_mbps

PAGE_SIZE = 8
ROW_BUTTONS = 3  # notificator: не більше 3 кнопок у рядку
MAX_QUERY = 100
MAX_REPORT = 3500  # повідомлення Telegram — до 4096 символів разом із заголовком
MAX_CAPTION = 950  # підпис фото з заголовком; ліміт Telegram 1024
MIN_NAME = 20  # коротше назва роздачі вже нічого не каже
ACCEPTED_TITLE = "🔎 Пошук"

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
    return OutgoingMessage(title=results_title(query), text=reason)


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


def results_title(query: str) -> str:
    return f"🔎 {short(query)}"


def page_count(record: SearchRecord) -> int:
    return max(1, -(-len(record.rows) // PAGE_SIZE))


def quality(res: str, hdr: str, source: str) -> str:
    """«4K Dolby Vision · WEB-DL» — для історії переглянутого."""
    screen = " ".join(w for w in (_RES.get(res, ""), "" if hdr == "SDR" else hdr) if w)
    return " · ".join(p for p in (screen, _SOURCE.get(source, "")) if p)


def _quality(row: SearchRow) -> str:
    screen = "" if row.hdr == "SDR" else row.hdr
    words = (_RES.get(row.res, ""), screen, _SOURCE.get(row.source, ""))
    return " ".join(word for word in words if word) or "якість невідома"


def size_text(size: int) -> str:
    if size <= 0:
        return "? ГБ"
    gigabytes = f"{size / 1024**3:.1f}".removesuffix(".0")
    return f"{gigabytes.replace('.', ',')} ГБ"


def _line(row: SearchRow, *, advice: bool = True) -> str:
    seeders = "?" if row.seeders < 0 else str(row.seeders)
    parts = [_quality(row), size_text(row.size)]
    if advice:
        parts += [f"👤{seeders}", "🇺🇦" if row.ua else ""]
        if _checked(row):
            parts.append(row.owned or row.advice)
        else:
            parts += [row.owned, _SHORT_VERDICT[Verdict.UNKNOWN]]
    return " · ".join(part for part in parts if part)


def _joined(blocks: tuple[list[str], ...]) -> str:
    return "\n\n".join("\n".join(block) for block in blocks if block)


def _name(title: str, width: int) -> str:
    return title if len(title) <= width else title[: width - 1] + "…"


def _has_quality(record: SearchRecord, star: SearchRow | None) -> bool:
    """Якісна роздача — це ⭐ не нижче порога. Коли порада не має з чого рахувати (нема тривалості),
    судимо лише за роздільністю й джерелом, щоб не казати «нема» через брак даних каталогу."""
    if record.rated:
        return is_quality(star)
    return any(
        _checked(r) and is_quality(r) and not r.advice.startswith("🔴")
        for r in record.rows
    )


def results(record: SearchRecord, page: int) -> tuple[str, Keyboard]:
    """Текст і кнопки сторінки `page` (з 1)."""
    rows = record.rows
    star, disc = best_picks([row for row in rows if _checked(row)])
    picks = [
        (icon, rows.index(pick) + 1, pick)
        for icon, pick in (("⭐", star), ("📀", disc))
        if pick is not None
    ]
    head = [
        " · ".join(
            part
            for part in (f"{icon} №{n}", _line(pick, advice=False), pick.check)
            if part
        )
        for icon, n, pick in picks
    ]
    head += [f"№{n}: {pick.dv_note}" for _, n, pick in picks if pick.dv_note]
    quality = _has_quality(record, star)
    if not rows:
        head.append(
            "Не знайшов потрібного." if record.dropped else "Нічого не знайдено."
        )
    if not quality:
        head.append("Нема якісної роздачі.")

    first = (page - 1) * PAGE_SIZE
    shown = list(enumerate(rows[first : first + PAGE_SIZE], first + 1))
    body = [f"{number}. {_line(row)}" for number, row in shown]

    footer = []
    if rows:
        footer.append(f"Сторінка {page} з {page_count(record)} · знайдено {len(rows)}")
    if record.trailers:
        footer.append(f"трейлери: {record.trailers}")
    tail = [" · ".join(footer), *(f"⚠️ {note}" for note in record.notes)]

    blocks = (head, body, [line for line in tail if line])
    text = _joined(blocks)
    doubtful = sum(row.doubt for _, row in shown)
    if doubtful:
        # Місце, що лишилось у підписі, ділимо між назвами сумнівних роздач.
        room = MAX_CAPTION - len(results_title(record.query)) - len(text)
        width = max(MIN_NAME, room // doubtful - 1)
        body = [
            f"{line}\n{_name(row.title, width)}" if row.doubt else line
            for line, (_, row) in zip(body, shown, strict=True)
        ]
        text = _joined((head, body, blocks[2]))
    return text, _keyboard(record, page, [n for n, _ in shown], quality)


def _keyboard(
    record: SearchRecord, page: int, numbers: list[int], quality: bool
) -> Keyboard:
    search = record.id.hex
    picks = [Button(str(n), Action.PICK, {"search": search, "n": n}) for n in numbers]
    keyboard = [
        tuple(picks[i : i + ROW_BUTTONS]) for i in range(0, len(picks), ROW_BUTTONS)
    ]
    turns = [
        Button(label, Action.PAGE, {"search": search, "page": target})
        for label, target in (("◀️", page - 1), ("▶️", page + 1))
        if 1 <= target <= page_count(record)
    ]
    if turns:
        keyboard.append(tuple(turns))
    if not quality:
        keyboard.append((Button("⏳ Чекати", Action.WAIT, {"search": search}),))
    return tuple(keyboard)
