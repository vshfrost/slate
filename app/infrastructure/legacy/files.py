"""Читання файлів стану torrserver-agent (`watched.md` і три JSON-списки) та файлу відповідностей.

Будь-яке відхилення від формату — `LegacyDataError` з файлом і місцем: мовчки нічого не пропускаємо.
"""

import json
import math
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

from application.ports.legacy import (
    WORK_MAP,
    LegacyData,
    LegacyDataError,
    LegacyMapping,
    LegacySample,
    LegacySeries,
    LegacyView,
    LegacyWait,
)
from domain.viewing.speed_calibration import SpeedSample
from infrastructure.media.prowlarr import without_apikey

WATCHED = "watched.md"
SERIES = "series_watch.json"
WAITLIST = "waitlist.json"
SPEED = "speed_log.json"

_COLUMNS = 10
_EMPTY = "—"
_DOWNLOADED = "⬇️ скачано"
_MAP_FIELDS = {"title", "year", "date", "type", "tmdb", "skip"}
_HASH_MAX = 64
# Інший запис — невідомо; обмеження довжини не дає числу вийти за межі колонки бази.
_SIZE = re.compile(r"([0-9]{1,6}(?:\.[0-9]+)?) GB")
_SEEDERS = re.compile(r"[0-9]{1,9}")
_GB = 1024**3
# Лише певні позначки мови старого агента; інші (`RU?`, `MULTI`, вільний текст) — невідомо.
_LANGUAGES = {
    "UA": ("ukr",),
    "RU": ("rus",),
    "UA/RU": ("ukr", "rus"),
    "UA/Eng": ("ukr", "eng"),
}


def read_folder(folder: Path) -> LegacyData:
    if not folder.is_dir():
        raise LegacyDataError(f"{folder}: такої теки нема")
    names = (WATCHED, SERIES, WAITLIST, SPEED)
    try:
        texts = {
            name: (folder / name).read_text(encoding="utf-8")
            for name in (*names, WORK_MAP)
            if (folder / name).exists()
        }
    except (OSError, UnicodeDecodeError) as error:
        raise LegacyDataError(f"не вдалося прочитати файл: {error}") from None
    if not any(name in texts for name in names):
        raise LegacyDataError(
            f"{folder}: нема жодного файла старого агента ({', '.join(names)})"
        )
    return LegacyData(
        views=_watched(texts[WATCHED]) if WATCHED in texts else (),
        series=_records(SERIES, texts, _series),
        waiting=_records(WAITLIST, texts, _wait),
        samples=_records(SPEED, texts, _sample),
        mapping=_unique(_records(WORK_MAP, texts, _mapping)),
        missing=tuple(name for name in names if name not in texts),
    )


def _watched(content: str) -> tuple[LegacyView, ...]:
    views: list[LegacyView] = []
    header = False
    for number, raw in enumerate(content.splitlines(), 1):
        line = raw.strip()
        if not header:  # перед таблицею — довільний текст
            header = line.startswith("| Дата |")
            continue
        if not line or line.startswith("|--"):
            continue
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) != _COLUMNS + 2 or cells[0] or cells[-1]:
            raise _broken_line(number)
        day, who, title, year, tracker, quality, size, seeders, language, note = (
            "" if cell == _EMPTY else cell for cell in cells[1:-1]
        )
        try:
            parsed = date.fromisoformat(day)
        except ValueError:
            raise _broken_line(number) from None
        if not title:
            raise _broken_line(number)
        downloaded = note.startswith(_DOWNLOADED)
        views.append(
            LegacyView(
                day=parsed,
                who=who,
                title=title,
                year=year,
                quality=quality,
                tracker=tracker,
                note=note.removeprefix(_DOWNLOADED).strip(),
                downloaded=downloaded,
                size=_size(size),
                seeders=int(seeders) if _SEEDERS.fullmatch(seeders) else None,
                languages=_LANGUAGES.get(language, ()),
                identity="|".join(cells[1:-2]),
            )
        )
    if not header:
        raise LegacyDataError(f"{WATCHED}: нема таблиці переглянутого")
    return tuple(views)


def _size(cell: str) -> int | None:
    found = _SIZE.fullmatch(cell)
    return None if found is None else round(float(found[1]) * _GB)


def _broken_line(number: int) -> LegacyDataError:
    return LegacyDataError(f"{WATCHED}: рядок {number} не схожий на запис таблиці")


def _records[T](
    name: str, texts: dict[str, str], parse: Callable[[dict[str, Any]], T]
) -> tuple[T, ...]:
    if name not in texts:
        return ()
    try:
        data = json.loads(texts[name])
    except ValueError as error:
        raise LegacyDataError(f"{name}: файл пошкоджений ({error})") from None
    if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
        raise LegacyDataError(f"{name}: файл пошкоджений (очікувався список записів)")
    found = []
    for number, entry in enumerate(data, 1):
        try:
            found.append(parse(entry))
        except (KeyError, TypeError, ValueError) as error:
            raise LegacyDataError(
                f"{name}: запис {number} неповний або пошкоджений "
                f"({type(error).__name__}: {error})"
            ) from None
    return tuple(found)


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("очікувався рядок")
    return value


def _int(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError("очікувалося ціле число")
    return value


def _optional_int(value: object) -> int | None:
    return None if value is None else _int(value)


def _day(value: object) -> date:
    return date.fromisoformat(_text(value))


def _optional_day(value: object) -> date | None:
    return None if value is None else _day(value)


def _series(entry: dict[str, Any]) -> LegacySeries:
    info_hash = _text(entry["hash"]).lower()
    if not 0 < len(info_hash) <= _HASH_MAX:
        raise ValueError("hash")
    url = _text(entry.get("download_url") or "")
    link = _text(entry.get("link") or "")
    if not url and link.startswith(("http://", "https://")):
        url = link
    added = _day(entry["added"])
    return LegacySeries(
        info_hash=info_hash,
        title=_text(entry["title"]),
        torrent_url=without_apikey(url) if url else "",
        have=_int(entry["have"]),
        total=_int(entry["total"]),
        added=added,
        changed=_optional_day(entry.get("changed_at")) or added,
        checked=_optional_day(entry.get("last_check")),
        dead=_optional_day(entry.get("dead_at")),
    )


def _wait(entry: dict[str, Any]) -> LegacyWait:
    kind = _text(entry["kind"])
    if kind not in ("movie", "series"):
        raise ValueError(f"kind: {kind}")
    notified = entry.get("notified")
    if notified is not None and not isinstance(notified, list):
        raise TypeError("notified")
    return LegacyWait(
        id=_text(entry["id"]),
        title=_text(entry["title"]),
        year=_optional_int(entry.get("year")),
        series=kind == "series",
        season=_int(entry["season"]) if kind == "series" else None,
        added=_day(entry["added"]),
        notified=None if notified is None else tuple(_int(n) for n in notified),
    )


def _mapping(entry: dict[str, Any]) -> LegacyMapping:
    if unknown := set(entry) - _MAP_FIELDS:
        raise ValueError(f"невідоме поле: {', '.join(sorted(unknown))}")
    title = _text(entry["title"]).strip()
    if not title:
        raise ValueError("title порожній")
    year = entry.get("year", "")
    skip = entry.get("skip", False)
    if not isinstance(skip, bool):
        raise TypeError("skip: очікувалося true чи false")
    work: tuple[Literal["movie", "tv"], int] | None = None
    if not skip:
        kind = _text(entry["type"])
        if kind not in ("movie", "tv"):
            raise ValueError(f"type: {kind}")
        tmdb_id = _int(entry["tmdb"])
        if tmdb_id <= 0:
            raise ValueError("tmdb")
        work = ("movie" if kind == "movie" else "tv", tmdb_id)
    elif "type" in entry or "tmdb" in entry:
        raise ValueError("skip не поєднується з type і tmdb")
    return LegacyMapping(
        number=0,  # номер дає `_unique`
        title=title,
        year=year if isinstance(year, str) else str(_int(year)),
        day=_optional_day(entry.get("date")),
        work=work,
    )


def _unique(entries: tuple[LegacyMapping, ...]) -> tuple[LegacyMapping, ...]:
    """Нумерує записи; два на ті самі назву, рік і дату — помилка."""
    seen: dict[tuple[str, str, date | None], int] = {}
    found = []
    for number, entry in enumerate(entries, 1):
        first = seen.setdefault((entry.title, entry.year, entry.day), number)
        if first != number:
            raise LegacyDataError(f"{WORK_MAP}: запис {number} повторює запис {first}")
        found.append(replace(entry, number=number))
    return tuple(found)


def _sample(entry: dict[str, Any]) -> LegacySample:
    mbps = entry["mbps"]
    if not isinstance(mbps, int | float) or not math.isfinite(mbps):
        raise TypeError("mbps")
    measured_at = datetime.fromisoformat(_text(entry["date"]))
    if measured_at.tzinfo is None:
        raise ValueError("date без часової зони")
    return LegacySample(
        sample=SpeedSample(
            tracker=_text(entry.get("tracker") or ""),
            seeders=_optional_int(entry.get("seeders")),
            leechers=_optional_int(entry.get("leechers")),
            mbps=float(mbps),
        ),
        measured_at=measured_at,
    )
