"""Чи краща нова версія за ту, що зараз на телевізорі (чисті функції).

Порівнюється за порядком якості листа ([`preference`](choice.py)): звичайна версія над екранкою, роздільність, діапазон,
джерело, мова. Активна версія може не відповідати умовам запису (людина поставила її сама): вона однаково порівнюється.
"""

from dataclasses import dataclass

from domain.waitlist.choice import Release, fits, preference
from domain.waitlist.conditions import Conditions


@dataclass(frozen=True, slots=True)
class OnScreen:
    """Версія в термінах умов: якість, чи відомі її мови (файл читали) і скільки серій сезону в ній (`None` — фільм чи невідомо)."""

    release: Release
    languages_known: bool = True
    episodes: int | None = None


def upgrades(conditions: Conditions, shown: OnScreen, new: OnScreen) -> bool:
    """Чи варто замінити `shown` на `new`: `new` відповідає умовам, має не менше серій і строго краща."""
    if not fits(conditions, new.release):
        return False
    if (
        new.episodes is not None
        and shown.episodes is not None
        and new.episodes < shown.episodes
    ):
        return False
    # Мовою, якої люди не вибирали, дивитись не хочуть: будь-яка версія з вибраною мовою краща.
    if shown.languages_known and not any(
        language in conditions.languages for language in shown.release.languages
    ):
        return True
    new_key = preference(conditions, new.release)
    shown_key = preference(conditions, shown.release)
    if not shown.languages_known:
        # Мов показаної версії не знаємо: мова не вирішує, лише якість.
        new_key, shown_key = new_key[:-1], shown_key[:-1]
    return new_key > shown_key
