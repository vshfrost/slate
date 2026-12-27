"""Коли той самий запит бере готовий пошук: ключ пошуку й скільки він свіжий."""

from collections.abc import Collection
from datetime import timedelta

REUSE_WINDOW = timedelta(
    minutes=30
)  # стільки готовий пошук (чи пошук, що йде) лишається свіжим


def reuse_key(  # noqa: PLR0913 — кожне налаштування пошуку окремим іменованим аргументом
    query: str,
    *,
    languages: Collection[str],
    min_quality: str,
    screeners: bool,
    disabled_trackers: Collection[str],
    advice: Collection[object] = (),
    title: tuple[str, int, int | None] | None = None,
) -> str:
    """Однаковий ключ — однаковий пошук: регістр і зайві пробіли в запиті не важать, зміна налаштувань пошуку важить.

    `advice` — що ще міняє поради видачі: ліміт місця, Dolby Vision і швидкість телевізора.
    `title` — вибраний тайтл (тип, id, сезон): пошук за ним не залежить від тексту запиту, бо шукає саме цей твір.
    """
    wanted = " ".join(query.split()).casefold() if title is None else title
    off = sorted({name.casefold() for name in disabled_trackers})
    return repr((wanted, tuple(languages), min_quality, screeners, off, tuple(advice)))
