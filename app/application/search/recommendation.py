"""Рекомендація версії: одна версія й спосіб — дивитися без завантаження чи завантажити (чисті функції).

Версії йдуть у порядку `version_list` (спершу якість, потім мова). Радимо найкращу з тих, що можна додати зараз.
Краща, яку додати не можна, названа в `better` з причиною. Версію з невідомими мовами не радимо ніколи, версію
з файлом, який не прочитано, — теж; ту, що вже стоїть, пропускаємо. Місце старої версії вільним не рахується.

Тексти причин лежать тут, в одному місці: їх бере і борда, і Telegram.
"""

from dataclasses import dataclass
from typing import Literal

from application.ports.searches import SearchRecord, SearchRow
from application.search import replies, version_list
from application.search.owned import Owned

type Action = Literal["stream", "download"]
type BetterCode = Literal["no_space", "downloads_down", "unread"]

_HOUR = 3600
_MEGA = 1_000_000

UNKNOWN_LANGUAGES = "Мови версій невідомі, тож нічого не радимо."
ALL_ADDED = "Усі придатні версії вже додано."
_NOTHING_NOW = "Жодну версію не можна додати зараз. "


@dataclass(frozen=True, slots=True)
class Better:
    """Краща версія, яку зараз додати не можна."""

    n: int
    reason_code: BetterCode
    reason: str
    missing_bytes: int | None = None  # лише для `no_space`


@dataclass(frozen=True, slots=True)
class Recommendation:
    n: int
    action: Action
    reason_code: Literal["speed_ok", "download_better"]
    reason: str
    better: Better | None = None


@dataclass(frozen=True, slots=True)
class Advice:
    """Що радимо; `message` — чому не радимо нічого."""

    recommendation: Recommendation | None
    message: str | None


def _measured(row: SearchRow) -> float | None:
    """Виміряна швидкість, Мбіт/с; оцінка за сідерами й відсутній замір — `None`."""
    return None if row.speed_source == "estimated" else row.speed_mbps


def _speed_ok(row: SearchRow) -> str:
    have, need = _measured(row), row.bitrate_mbps
    if have and need:
        times = f"{have / need:.1f}".replace(".", ",")
        return f"Можна дивитися без повного завантаження, швидкість {times}× від потрібної."
    return "Можна дивитися без повного завантаження."


def _download_better(row: SearchRow) -> str:
    speed = _measured(row)
    if not speed:
        return "Краще спершу завантажити, бо швидкість не виміряно."
    if row.size <= 0:
        return "Краще спершу завантажити."
    hours = row.size * 8 / (speed * _MEGA) / _HOUR
    if hours < 1:
        return "Краще спершу завантажити, менш як за годину."
    return f"Краще спершу завантажити, близько {round(hours)} год."


def _no_space(missing: int) -> str:
    return f"Бракує місця: потрібно ще {replies.size_text(missing)}."


_DOWNLOADS_DOWN = "Завантаження недоступне: qBittorrent не відповідає."
_UNREAD = "Файл не вдалося перевірити."


def _pick(
    n: int, row: SearchRow, better: Better | None, *, stream: bool
) -> Recommendation:
    if stream:
        return Recommendation(n, "stream", "speed_ok", _speed_ok(row), better)
    reason = _download_better(row)
    return Recommendation(n, "download", "download_better", reason, better)


def _blocked(record: SearchRecord, n: int, row: SearchRow) -> Better:
    """Чому придатну версію зараз не додати скачуванням."""
    left = record.space_left or 0
    if not record.space_counted:
        return Better(n, "downloads_down", _DOWNLOADS_DOWN)
    missing = max(row.size - left, 0)
    return Better(n, "no_space", _no_space(missing), missing)


def recommend(record: SearchRecord, owned: Owned) -> Advice:
    """Радить найкращу версію, яку можна додати зараз; `better` — краща, яку не можна."""
    better: Better | None = None
    unknown = installed = False
    for index in version_list.suited(record, oversized=True):
        row, n = record.rows[index], index + 1
        if row.info_hash and owned.label(row.info_hash):
            installed = True
            continue
        if row.unread:
            better = better or Better(n, "unread", _UNREAD)
            continue
        if not row.langs.strip():
            unknown = True
            continue
        if replies.usable(record, row)[0]:
            return Advice(_pick(n, row, better, stream=True), None)
        if replies.can_download(row, record.space_left):
            if record.space_counted:
                return Advice(_pick(n, row, better, stream=False), None)
            better = better or _blocked(record, n, row)
        elif replies.oversized(record, row):
            better = better or _blocked(record, n, row)
    return Advice(None, _nothing(record, better, unknown=unknown, installed=installed))


def _nothing(
    record: SearchRecord, better: Better | None, *, unknown: bool, installed: bool
) -> str:
    if better is not None:
        return _NOTHING_NOW + better.reason
    if unknown:
        return UNKNOWN_LANGUAGES
    if installed:
        return ALL_ADDED
    return replies.nothing_shown(record)
