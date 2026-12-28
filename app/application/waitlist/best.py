"""Найкраща роздача знайденого: її додає «Додати» на борді й показує картка."""

from dataclasses import dataclass

from application.ports.searches import SearchRow
from application.ports.waitlist import WaitEntry
from application.waitlist.choice import narrow, ranked


@dataclass(frozen=True, slots=True)
class Best:
    n: int  # місце роздачі в повній видачі (для старої пропозиції — номер кнопки)
    row: SearchRow
    stream: bool  # як додати за замовчуванням
    others: int  # скільки ще підхожих варіантів


def best_of(entry: WaitEntry) -> Best | None:
    """Найкраща роздача знайденого; `None` — нема що додати."""
    offer = entry.offer
    if not entry.found or offer is None or not offer.rows:
        return None
    record = offer.record
    if record is None:
        return Best(1, offer.rows[0], True, len(offer.rows) - 1)
    picks = ranked(narrow(record, entry.conditions), entry.conditions)
    chosen = next((pick for pick in picks if pick.stream), None) or next(
        iter(picks), None
    )
    if chosen is None:
        return None
    return Best(
        chosen.index + 1, record.rows[chosen.index], chosen.stream, len(picks) - 1
    )
