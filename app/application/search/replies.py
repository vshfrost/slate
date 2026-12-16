"""Тексти пошуку. Підпис фото в Telegram — до 1024 символів, тож рядки короткі.

Ні посилань, ні назв роздач тут нема: лише якість, вага, сіди й порада.
"""

from application.ports.messenger import Button, OutgoingMessage
from application.ports.searches import SearchRecord, SearchRow
from domain.identity.access import Action
from domain.releases.quality_sort import best_picks, is_quality

PAGE_SIZE = 8
ROW_BUTTONS = 3  # notificator: не більше 3 кнопок у рядку
MAX_QUERY = 100
SEARCHING_TITLE = "🔎 шукаю …"

_RES = {"2160p": "4K", "1080p": "1080p", "720p": "720p"}
_SOURCE = {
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


def searching(query: str, poster: str | None) -> OutgoingMessage:
    return OutgoingMessage(title=SEARCHING_TITLE, text=short(query), image=poster)


def search_expired() -> OutgoingMessage:
    return OutgoingMessage(title="Пошук застарів", text="Пошук застарів, повтори.")


def release_card_later(number: int) -> OutgoingMessage:
    return OutgoingMessage(
        title=f"Роздача {number}", text="Картка роздачі з'явиться пізніше."
    )


def waiting_later() -> OutgoingMessage:
    return OutgoingMessage(title="Чекати", text="Лист очікування з'явиться пізніше.")


def results_title(query: str) -> str:
    return f"🔎 {short(query)}"


def page_count(record: SearchRecord) -> int:
    return max(1, -(-len(record.rows) // PAGE_SIZE))


def _quality(row: SearchRow) -> str:
    screen = "" if row.hdr == "SDR" else row.hdr
    words = (_RES.get(row.res, ""), screen, _SOURCE.get(row.source, ""))
    return " ".join(word for word in words if word) or "якість невідома"


def _size(size: int) -> str:
    if size <= 0:
        return "? ГБ"
    gigabytes = f"{size / 1024**3:.1f}".removesuffix(".0")
    return f"{gigabytes.replace('.', ',')} ГБ"


def _line(row: SearchRow, *, advice: bool = True) -> str:
    seeders = "?" if row.seeders < 0 else str(row.seeders)
    parts = [_quality(row), _size(row.size)]
    if advice:
        parts += [f"👤{seeders}", "🇺🇦" if row.ua else "", row.advice]
    return " · ".join(part for part in parts if part)


def _has_quality(record: SearchRecord, star: SearchRow | None) -> bool:
    """Якісна роздача — це ⭐ не нижче порога. Коли порада не має з чого рахувати (нема тривалості),
    судимо лише за роздільністю й джерелом, щоб не казати «нема» через брак даних TMDB."""
    if record.rated:
        return is_quality(star)
    return any(is_quality(r) and not r.advice.startswith("🔴") for r in record.rows)


def results(record: SearchRecord, page: int) -> tuple[str, Keyboard]:
    """Текст і кнопки сторінки `page` (з 1)."""
    rows = record.rows
    star, disc = best_picks(rows)
    head = [
        f"{icon} №{rows.index(pick) + 1} · {_line(pick, advice=False)}"
        for icon, pick in (("⭐", star), ("📀", disc))
        if pick is not None
    ]
    quality = _has_quality(record, star)
    if not rows:
        head.append("Нічого не знайдено.")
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
    text = "\n\n".join("\n".join(block) for block in blocks if block)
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
