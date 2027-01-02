"""Чи краща нова версія за ту, що зараз на телевізорі (чисті функції).

Порівнюється за спільним порядком версій ([`preference`](choice.py)): звичайна версія над екранкою, роздільність, діапазон,
джерело, мова. Активна версія може не відповідати умовам запису (людина поставила її сама): вона однаково порівнюється.
"""

from dataclasses import dataclass

from domain.releases.version_order import quality_key
from domain.waitlist.choice import Release, fits, preference, version_of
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
    if not shown.languages_known:
        # Мов показаної версії не знаємо: мова не вирішує, лише якість.
        return quality_key(version_of(new.release)) > quality_key(
            version_of(shown.release)
        )
    return preference(conditions, new.release) > preference(conditions, shown.release)
