"""Чому стеження за роздачею не ввімкнути: кожна причина має свій код для API."""

from domain.shared.errors import Conflict


class WatchRefused(Conflict):
    """База відмов: підкласи задають код і текст."""

    code = "series_watch_refused"


class NotUpdatable(WatchRefused):
    """Magnet чи власний `.torrent`: топік не віддасть новішої роздачі."""

    code = "series_not_updatable"


class SeasonComplete(WatchRefused):
    """Усі серії сезону вже є: стежити нема за чим."""

    code = "series_complete"


class TotalUnknown(WatchRefused):
    """Скільки серій має бути, невідомо: неповний сезон не визначити."""

    code = "series_total_unknown"


class NoLink(WatchRefused):
    """Посилання на оновлення не збережено (запис зроблено до появи поля)."""

    code = "series_no_link"
