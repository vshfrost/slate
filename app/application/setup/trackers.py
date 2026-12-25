"""Вибір трекерів у майстрі: короткий список із позначками, «всі», пошук, трекери з акаунтом."""

import difflib
from collections.abc import Sequence
from dataclasses import dataclass

from application.ports.setup import ChecklistRow, IndexerOffer, ProwlarrServer
from application.setup.wizard import StepContext

INDEXERS = "prowlarr:indexers"
INDEXERS_MORE = "prowlarr:indexers:more"
INDEXERS_SEARCH = "prowlarr:indexers:search"
RETRY = "prowlarr:retry"
ACCOUNT = "prowlarr:account"
ACCOUNT_USER = "prowlarr:account:user"
ACCOUNT_PASSWORD = "prowlarr:account:password"  # noqa: S105 — назва питання, не секрет

_HEADING = "Де шукати? Enter — додати позначені."
_ALL_ROW = "Усі публічні трекери"
_SEARCH_ROW = "Пошук за назвою"
_ADDED_NOTE = "(вже додано, прибрати лише в Prowlarr)"
_ALL_WORDS = ("всі", "все", "all")
_SEARCH_WORD = "пошук"
_NAME_WIDTH = 15
_CLOSE_MATCH = 0.6


@dataclass(frozen=True, slots=True)
class Tracker:
    name: str  # як у схемах Prowlarr
    about: str
    marked: bool  # позначений, коли нічого з цього списку ще не додано


# Назви, порядок і описи затверджені: не міняти без рішення людини.
TRACKERS = (
    Tracker("NoNaMe Club", "фільми й серіали, російська, трохи української", True),
    Tracker("Knaben", "пошук по багатьох трекерах", True),
    Tracker("YTS", "фільми англійською", True),
    Tracker("Nyaa.si", "аніме, субтитри", False),
    Tracker("SubsPlease", "нові серії аніме, англійські субтитри", False),
)
_LISTED = {tracker.name for tracker in TRACKERS}
# Номер у питанні, назва в Prowlarr, ключові слова для вибору за назвою.
_ACCOUNTS = (("Toloka.to", "toloka"), ("UATorrent", "uatorrent"))
_ACCOUNT_INTRO = (
    "Українська озвучка: маєш акаунт Toloka чи UATorrent?",
    "Введи логін і пароль або натисни Enter, щоб пропустити.",
)


def _numbers(text: str, count: int) -> list[int] | None:
    """Номери зі списку через кому → індекси з нуля; будь-що інше → `None`."""
    items = [part.strip() for part in text.split(",")]
    if not all(item.isdecimal() and 1 <= int(item) <= count for item in items):
        return None
    return [int(item) - 1 for item in items]


def _similar(offers: Sequence[IndexerOffer], query: str) -> list[IndexerOffer]:
    needle = query.lower()
    found = [offer for offer in offers if needle in offer.name.lower()]
    if found:
        return found
    by_name = {offer.name.lower(): offer for offer in offers}
    close = difflib.get_close_matches(needle, by_name, n=10, cutoff=_CLOSE_MATCH)
    return [by_name[name] for name in close]


def _toggle(marked: dict[str, None], name: str) -> None:
    if name in marked:
        del marked[name]
    else:
        marked[name] = None


def _set_marks(
    marked: dict[str, None], names: Sequence[str], flags: Sequence[bool]
) -> None:
    for name, flag in zip(names, flags, strict=True):
        if flag:
            marked.setdefault(name)
        else:
            marked.pop(name, None)


def _is_outside(offer: IndexerOffer) -> bool:
    """Доданий поза коротким списком: прибрати його можна лише в самому Prowlarr."""
    return offer.added and offer.name not in _LISTED


def _browse_list(
    ctx: StepContext,
    title: str,
    offers: Sequence[IndexerOffer],
    marked: dict[str, None],
) -> bool:
    """Той самий список з позначками для довільних трекерів; `False` — термінал не інтерактивний."""
    rows = [
        ChecklistRow(
            offer.name,
            _ADDED_NOTE if _is_outside(offer) else "",
            offer.name in marked,
            fixed=_is_outside(offer),
        )
        for offer in offers
    ]
    result = ctx.checklist(INDEXERS_MORE, title, rows)
    if result is None:
        return False
    _set_marks(marked, [offer.name for offer in offers], result.marked)
    return True


def _browse(
    ctx: StepContext,
    title: str,
    offers: Sequence[IndexerOffer],
    marked: dict[str, None],
) -> None:
    if _browse_list(ctx, title, offers, marked):
        return
    _browse_numbers(ctx, title, offers, marked)


def _browse_numbers(
    ctx: StepContext,
    title: str,
    offers: Sequence[IndexerOffer],
    marked: dict[str, None],
) -> None:
    """Список з номерами: номер ставить чи знімає позначку, Enter — назад до короткого списку."""
    while True:
        ctx.say(title)
        for number, offer in enumerate(offers, 1):
            mark = "x" if offer.name in marked else " "
            note = " (вже додано)" if offer.added and offer.name not in _LISTED else ""
            ctx.say(f"  [{mark}] {number}. {offer.name}{note}")
        answer = ctx.ask(
            INDEXERS_MORE,
            "Номер (кілька через кому) — позначити чи зняти, Enter — назад",
            "",
        )
        if not answer:
            return
        picked = _numbers(answer, len(offers))
        if picked is None:
            ctx.say(
                f"Не зрозумів «{answer}». Введи номер зі списку (1–{len(offers)}) або Enter."
            )
            continue
        for index in picked:
            offer = offers[index]
            if offer.added and offer.name not in _LISTED:
                ctx.say(
                    f"{offer.name}: уже є в Prowlarr; прибрати його можна лише там."
                )
            else:
                _toggle(marked, offer.name)


def _rows(marked: dict[str, None]) -> list[str]:
    """Назви короткого списку, далі позначені з «всі» чи пошуку."""
    return [t.name for t in TRACKERS] + [n for n in marked if n not in _LISTED]


def _show(ctx: StepContext, marked: dict[str, None]) -> None:
    about = {t.name: t.about for t in TRACKERS}
    ctx.say(_HEADING)
    for number, name in enumerate(_rows(marked), 1):
        mark = "x" if name in marked else " "
        line = f"  [{mark}] {number}. {name:<{_NAME_WIDTH}}{about.get(name, '')}"
        ctx.say(line.rstrip())


def _search(
    ctx: StepContext,
    publics: Sequence[IndexerOffer],
    marked: dict[str, None],
    query: str,
) -> None:
    found = _similar(publics, query)
    if found:
        _browse(ctx, f"Трекери за запитом «{query}»:", found, marked)
    else:
        ctx.say(f"За запитом «{query}» трекерів не знайдено.")


def _select(
    ctx: StepContext, publics: Sequence[IndexerOffer], marked: dict[str, None]
) -> None:
    """Список зі стрілками й пробілом; нема інтерактивного термінала → номери."""
    while True:
        names = _rows(marked)
        about = {t.name: t.about for t in TRACKERS}
        rows = [ChecklistRow(n, about.get(n, ""), n in marked) for n in names]
        result = ctx.checklist(INDEXERS, _HEADING, rows, (_ALL_ROW, _SEARCH_ROW))
        if result is None:
            _select_numbers(ctx, publics, marked)
            return
        _set_marks(marked, names, result.marked)
        if result.action is None:
            return
        if result.action == 0:
            _browse(ctx, "Усі публічні трекери Prowlarr:", publics, marked)
        elif query := ctx.ask(INDEXERS_SEARCH, "Назва трекера (Enter — назад)", ""):
            _search(ctx, publics, marked, query)


def _select_numbers(
    ctx: StepContext, publics: Sequence[IndexerOffer], marked: dict[str, None]
) -> None:
    show = True
    while True:
        if show:
            _show(ctx, marked)
        show = True
        answer = ctx.ask(INDEXERS, "Номер, «всі», «пошук <назва>» чи Enter", "")
        if not answer:
            return
        lowered = answer.lower()
        rows = _rows(marked)
        if lowered in _ALL_WORDS:
            _browse(ctx, "Усі публічні трекери Prowlarr:", publics, marked)
        elif lowered.startswith(f"{_SEARCH_WORD} ") and (
            query := answer[len(_SEARCH_WORD) :].strip()
        ):
            _search(ctx, publics, marked, query)
        elif (picked := _numbers(answer, len(rows))) is not None:
            for index in picked:
                _toggle(marked, rows[index])
        else:
            ctx.say(
                f"Не зрозумів «{answer}». Можна ввести: номер зі списку (1–{len(rows)}), "
                "кілька номерів через кому, «всі», «пошук <назва>» або Enter."
            )
            show = False


def _apply(
    ctx: StepContext, server: ProwlarrServer, tag: int, marked: dict[str, None]
) -> None:
    for name in marked:
        offer = server.offer(name)
        if offer is None:
            ctx.say(f"{name}: нема в Prowlarr, пропущено.")
        elif offer.added:
            ctx.say(f"{name}: вже додано.")
        elif server.add_indexer(name, tag) is None:
            ctx.say(f"{name}: додано.")
        else:
            ctx.say(f"{name}: не відповів, тому не додано.")
    # Прибирається лише те, що є в короткому списку: решту додав сам користувач.
    for tracker in TRACKERS:
        offer = server.offer(tracker.name)
        if tracker.name not in marked and offer is not None and offer.added:
            server.remove_indexer(tracker.name)
            ctx.say(f"{tracker.name}: прибрано.")


def choose_trackers(ctx: StepContext, server: ProwlarrServer, tag: int) -> None:
    publics = server.public_indexers()
    added = {offer.name for offer in publics if offer.added}
    listed_added = [t.name for t in TRACKERS if t.name in added]
    marked = dict.fromkeys(
        listed_added or [t.name for t in TRACKERS if t.marked],
    )
    while True:
        _select(ctx, publics, marked)
        _apply(ctx, server, tag, marked)
        if server.has_indexers():
            return
        ctx.say("Жодного трекера не додано: пошук нічого не знайде.")
        if not ctx.confirm(RETRY, "Вибрати інші трекери?", default=True):
            return


def _account_name(answer: str) -> str | None:
    lowered = answer.lower()
    for number, (name, word) in enumerate(_ACCOUNTS, 1):
        if lowered in {str(number), word, name.lower()}:
            return name
    return None


def _log_in(ctx: StepContext, server: ProwlarrServer, tag: int, name: str) -> bool:
    """Логін і пароль, доки Prowlarr не прийме; порожній логін — пропустити. Пароль нікуди не пишеться й не виводиться."""
    while True:
        user = ctx.ask(ACCOUNT_USER, f"Логін на {name}, Enter — пропустити", "")
        if not user:
            return False
        password = ctx.secret(ACCOUNT_PASSWORD, f"Пароль на {name}")
        if not password:
            ctx.say("Пароль порожній.")
        elif server.add_indexer(name, tag, username=user, password=password) is None:
            ctx.say(f"{name}: додано.")
            return True
        else:
            ctx.say(
                f"{name}: Prowlarr не прийняв логін і пароль. "
                "Перевір їх і спробуй ще раз або натисни Enter, щоб пропустити."
            )


def add_account_trackers(ctx: StepContext, server: ProwlarrServer, tag: int) -> None:
    pending = []
    for known, _word in _ACCOUNTS:
        offer = server.offer(known)
        if offer is not None and offer.added:
            ctx.say(f"{known}: вже додано.")
        else:
            pending.append(known)
    if not pending:
        return
    for line in _ACCOUNT_INTRO:
        ctx.say(line)
    while pending:
        answer = ctx.ask(
            ACCOUNT, "Який трекер: 1 — Toloka, 2 — UATorrent, Enter — пропустити", ""
        )
        if not answer:
            return
        name = _account_name(answer)
        if name is None:
            ctx.say(
                f"Не зрозумів «{answer}». Введи 1 (Toloka), 2 (UATorrent) або Enter, щоб пропустити."
            )
        elif name not in pending:
            ctx.say(f"{name}: вже додано.")
        elif server.offer(name) is None:
            ctx.say(f"{name}: нема в Prowlarr, пропущено.")
            pending.remove(name)
        elif _log_in(ctx, server, tag, name):
            pending.remove(name)
