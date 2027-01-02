"""Порядок версій видачі: одна функція для борди й автопошуку (`domain.releases.version_order`)."""

from collections.abc import Sequence

from application.ports.searches import SearchRecord, SearchRow
from application.search import replies
from domain.releases.quality_sort import is_wanted
from domain.releases.version_order import Version, order
from domain.series.episode_count import from_name
from domain.settings.values import short_language


def version_of(row: SearchRow) -> Version:
    """Рядок видачі в термінах порядку: мови з доріжок прочитаного файлу, серії з файлів чи назви."""
    languages = dict.fromkeys(
        short for code in row.langs.split() if (short := short_language(code))
    )
    counted = row.episodes or from_name(row.title)
    return Version(
        resolution=row.res,
        range=row.hdr,
        source=row.source,
        languages=tuple(languages),
        episodes=None if counted is None else counted.have,
    )


def ordered(rows: Sequence[SearchRow], languages: Sequence[str]) -> list[int]:
    """Місця рядків, що підходять за мовами, найкращі першими."""
    return order([version_of(row) for row in rows], languages)


def suited(record: SearchRecord, *, oversized: bool = False) -> list[int]:
    """Місця придатних версій видачі за налаштуваннями пошуку, найкращі першими.

    Придатна: перевірена й годиться для стріму чи скачування (або файл не вдалося прочитати), не нижча за найнижчу
    якість, не відсіяна за мовою чи сідерами. `oversized` — додати й ті, що не влазять у залишок місця: для них
    рекомендація називає причину, а в список версій вони не йдуть.
    """
    eligible = [
        index
        for index, row in enumerate(record.rows)
        if not row.unwanted
        and not row.hidden
        and is_wanted(row, record.min_quality, record.screeners)
        and (
            any(replies.usable(record, row))
            or (row.unread and bool(row.check))
            or (oversized and replies.oversized(record, row))
        )
    ]
    rows = [record.rows[index] for index in eligible]
    return [eligible[place] for place in ordered(rows, record.languages)]
