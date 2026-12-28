"""Чи краща нова версія за ту, що зараз на телевізорі (чисті функції).

Порівнюється за порядком якості листа ([`preference`](choice.py)): звичайна версія над екранкою, роздільність, діапазон,
джерело, мова. Активна версія може не відповідати умовам запису (людина поставила її сама): вона однаково порівнюється.
"""

from dataclasses import dataclass

from domain.waitlist.choice import Release
from domain.waitlist.conditions import Conditions


@dataclass(frozen=True, slots=True)
class OnScreen:
    """Версія в термінах умов: якість, чи відомі її мови (файл читали) і скільки серій сезону в ній (`None` — фільм чи невідомо)."""

    release: Release
    languages_known: bool = True
    episodes: int | None = None


def upgrades(conditions: Conditions, shown: OnScreen, new: OnScreen) -> bool:
    """Чи варто замінити `shown` на `new`: `new` відповідає умовам, має не менше серій і строго краща."""
    raise NotImplementedError
