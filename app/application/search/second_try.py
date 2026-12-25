"""Друга спроба для 4K, що не прочиталась: кого повторюємо (чиста функція без мережі й запису)."""

from application.ports.searches import SearchRecord
from application.search import replies
from domain.search.check_order import MIN_SEEDERS, stream_estimate
from domain.search.title_languages import listed_languages

MAX_PER_LANGUAGE = 4  # стільки повторів на мову
_4K = "2160p"


def second_try(record: SearchRecord) -> list[tuple[int, tuple[str, ...]]]:
    """Місця роздач для другої спроби й мови, заради яких їх обрано.

    Лише коли перевірено всі роздачі й вибору ще не було. Мова без ▶️ у 4K бере до
    `MAX_PER_LANGUAGE` нечитаних 4K із сідерами: першими ті, що за оцінкою потягнуть стрім,
    далі ті, де мову названо, далі без названої мови. Роздача для кількох мов рахується кожній.
    """
    rows = record.rows
    if not record.languages or any(not r.check or r.retry_for for r in rows):
        return []
    has_stream = replies.streams_in_4k(record)
    missing = [code for code in record.languages if code not in has_stream]
    pool = [
        i
        for i, row in enumerate(rows)
        if row.unread
        and not row.retried
        and row.res == _4K
        and row.seeders >= MIN_SEEDERS
    ]
    named = {i: listed_languages(rows[i].title, record.languages) for i in pool}
    queues = {}
    for language in missing:
        mine = [i for i in pool if language in named[i] or not named[i]]
        mine.sort(
            key=lambda i: (
                stream_estimate(rows[i].advice) is not True,
                language not in named[i],
                i,
            )
        )
        queues[language] = mine[:MAX_PER_LANGUAGE]
    chosen: dict[int, list[str]] = {}
    for place in range(MAX_PER_LANGUAGE):
        for language, queue in queues.items():
            if place < len(queue):
                chosen.setdefault(queue[place], []).append(language)
    return [(index, tuple(languages)) for index, languages in chosen.items()]


def summary(record: SearchRecord) -> list[tuple[str, int, int]]:
    """Для кожної мови, заради якої були повтори: (мова, скільки повторено, скільки прочиталось)."""
    result = []
    for language in record.languages:
        mine = [r for r in record.rows if language in r.retry_for.split()]
        if mine:
            done = [r for r in mine if r.retried]
            result.append((language, len(done), sum(not r.unread for r in done)))
    return result
