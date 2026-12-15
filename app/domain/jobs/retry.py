"""Політика повторів задачі: пауза між спробами зростає, спроб не більше N."""

from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True, slots=True, kw_only=True)
class RetryPolicy:
    max_attempts: int
    base_delay: timedelta
    max_delay: timedelta
    factor: int = 2
    # Задача, захоплена давніше, вважається покинутою воркером, що впав.
    abandoned_after: timedelta = timedelta(minutes=15)

    def next_delay(self, attempts_made: int) -> timedelta | None:
        """Пауза перед наступною спробою; `None` — спроби вичерпано."""
        if attempts_made >= self.max_attempts:
            return None
        multiplier: int = self.factor ** max(attempts_made - 1, 0)
        delay = self.base_delay * multiplier
        return min(delay, self.max_delay)
