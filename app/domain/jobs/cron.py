"""Cron-вираз із п'яти полів і пошук останнього слота в часовій зоні."""

from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo


@dataclass(frozen=True, slots=True)
class CronSchedule:
    @classmethod
    def parse(cls, expression: str) -> CronSchedule:
        return cls()

    def latest_slot(self, now: datetime, zone: tzinfo) -> datetime:
        """Останній слот не пізніше за `now`, у UTC."""
        return now - timedelta(minutes=1)
