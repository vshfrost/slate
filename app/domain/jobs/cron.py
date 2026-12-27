"""Cron-вираз із п'яти полів і пошук останнього слота в часовій зоні.

Поля: хвилина, година, день місяця, місяць, день тижня (0–7, 0 і 7 — неділя).
Кожне поле: `*`, число, діапазон `a-b`, крок `*/n` чи `a-b/n`, або список через кому.
Імен місяців і днів нема. Якщо обмежені і день місяця, і день тижня, слот настає, коли
збігся будь-який із них (як у класичному cron).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from domain.shared.errors import InvalidValue

# Скільки днів назад шукаємо слот: 29 лютого трапляється раз на 4 роки (з запасом на 2100 рік).
_SEARCH_DAYS = 366 * 8

_FIELDS = (
    ("хвилина", 0, 59),
    ("година", 0, 23),
    ("день місяця", 1, 31),
    ("місяць", 1, 12),
    ("день тижня", 0, 7),
)


def _parse_field(raw: str, name: str, low: int, high: int) -> frozenset[int]:
    values: set[int] = set()
    for part in raw.split(","):
        values |= _parse_part(part, name, low, high)
    return frozenset(values)


def _number(raw: str, name: str) -> int:
    if not raw.isascii() or not raw.isdigit():
        raise InvalidValue("cron", f"Поле «{name}»: «{raw}» не число")
    return int(raw)


def _parse_part(part: str, name: str, low: int, high: int) -> set[int]:
    span, _, step_raw = part.partition("/")
    step = _number(step_raw, name) if step_raw else 1
    if step < 1:
        raise InvalidValue("cron", f"Поле «{name}»: крок має бути не менше 1")
    if span == "*":
        start, end = low, high
    elif "-" in span:
        first, _, last = span.partition("-")
        start, end = _number(first, name), _number(last, name)
    else:
        start = _number(span, name)
        end = high if step_raw else start
    if not low <= start <= end <= high:
        raise InvalidValue(
            "cron",
            f"Поле «{name}»: «{part}» поза межами {low}–{high} чи діапазон порожній",
        )
    return set(range(start, end + 1, step))


@dataclass(frozen=True, slots=True)
class CronSchedule:
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]  # 0 = неділя
    any_day: bool
    any_weekday: bool

    @classmethod
    def parse(cls, expression: str) -> CronSchedule:
        parts = expression.split()
        if len(parts) != len(_FIELDS):
            raise InvalidValue(
                "cron", f"Cron-вираз має {len(_FIELDS)} полів, а не {len(parts)}"
            )
        minutes, hours, days, months, weekdays = (
            _parse_field(raw, name, low, high)
            for raw, (name, low, high) in zip(parts, _FIELDS, strict=True)
        )
        return cls(
            minutes=minutes,
            hours=hours,
            days=days,
            months=months,
            weekdays=frozenset(day % 7 for day in weekdays),
            any_day=parts[2].startswith("*"),
            any_weekday=parts[4].startswith("*"),
        )

    def _matches_day(self, day: date) -> bool:
        if day.month not in self.months:
            return False
        in_days = day.day in self.days
        in_weekdays = day.isoweekday() % 7 in self.weekdays
        if self.any_day or self.any_weekday:
            return in_days and in_weekdays
        return in_days or in_weekdays

    def latest_slot(self, now: datetime, zone: tzinfo) -> datetime:
        """Останній слот не пізніше за `now`, у UTC. Слоти — за настінним часом у `zone`.

        Час, якого нема через перехід на літній, пропускається; час, що настає двічі, рахується
        за першим входженням.
        """
        local_now = now.astimezone(zone)
        for back in range(_SEARCH_DAYS):
            day = local_now.date() - timedelta(days=back)
            if not self._matches_day(day):
                continue
            for hour in sorted(self.hours, reverse=True):
                for minute in sorted(self.minutes, reverse=True):
                    slot = self._existing(day, hour, minute, zone)
                    if slot is not None and slot <= now:
                        return slot
        raise InvalidValue("cron", "Слотів за останні вісім років нема")

    def next_slot(self, now: datetime, zone: tzinfo) -> datetime:
        """Перший слот строго пізніше за `now`, у UTC; правила переходу годинника — як у `latest_slot`."""
        local_now = now.astimezone(zone)
        for ahead in range(_SEARCH_DAYS):
            day = local_now.date() + timedelta(days=ahead)
            if not self._matches_day(day):
                continue
            for hour in sorted(self.hours):
                for minute in sorted(self.minutes):
                    slot = self._existing(day, hour, minute, zone)
                    if slot is not None and slot > now:
                        return slot
        raise InvalidValue("cron", "Слотів на найближчі вісім років нема")

    @staticmethod
    def _existing(day: date, hour: int, minute: int, zone: tzinfo) -> datetime | None:
        wall = datetime.combine(day, time(hour, minute), tzinfo=zone)
        slot = wall.astimezone(UTC)
        # Нестача часу (перехід на літній): зворотне перетворення не збігається з настінним часом.
        return (
            slot
            if slot.astimezone(zone).replace(tzinfo=None) == wall.replace(tzinfo=None)
            else None
        )


def daily(times: Sequence[time]) -> tuple[CronSchedule, ...]:
    """Cron на кожен час доби: по виразу на час."""
    return tuple(CronSchedule.parse(f"{at.minute} {at.hour} * * *") for at in times)


def next_daily(times: Sequence[time], now: datetime, zone: tzinfo) -> datetime:
    """Найближча щоденна перевірка з `times` строго після `now`, у `zone`."""
    return min(cron.next_slot(now, zone) for cron in daily(times)).astimezone(zone)
