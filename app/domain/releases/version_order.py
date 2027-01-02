"""Єдиний порядок версій для борди й автопошуку: спершу якість, потім мова (чисті функції).

Якість: звичайна версія над екранкою → роздільність → HDR → джерело. Мова вирішує лише за рівної якості: раніша
в налаштуваннях перемагає, невідома — після відомих. Далі — більше серій. Версія, у якій вибраних мов точно нема,
не підходить; невідомі мови (порожній список) не ховають версію.
"""

from collections.abc import Sequence
from dataclasses import dataclass

_RESOLUTION = {"720p": 1, "1080p": 2, "2160p": 3, "4K": 3}
_HDR = {"HDR": 1, "HDR10": 1, "HDR10+": 2, "Dolby Vision": 3}
_PLAIN_HDR = 1  # Dolby Vision, якого телевізор не підтримує, не краще за HDR10
_SOURCE = {"hdtv": 1, "webrip": 1, "bluray": 2, "bdrip": 2, "web-dl": 3, "remux": 4}
_CAM = "cam"
_NO_LANGUAGE = 1_000


@dataclass(frozen=True, slots=True)
class Version:
    """Версія в термінах порядку: якість, мови доріжок (короткі коди; порожньо — невідомі) і серії сезону."""

    resolution: str
    range: str
    source: str
    languages: tuple[str, ...] = ()
    episodes: int | None = None


def quality_key(version: Version, *, tv_dv: bool = True) -> tuple[int, ...]:
    """Ключ якості: що більший, то краща версія."""
    hdr = _HDR.get(version.range, 0)
    if version.range == "Dolby Vision" and not tv_dv:
        hdr = _PLAIN_HDR
    return (
        0 if version.source == _CAM else 1,
        _RESOLUTION.get(version.resolution, 0),
        hdr,
        _SOURCE.get(version.source, 0),
    )


def language_key(version: Version, languages: Sequence[str]) -> tuple[int, int]:
    """Ключ мови: відомі мови над невідомими, серед них — раніша в налаштуваннях вища."""
    priority = min(
        (languages.index(code) for code in version.languages if code in languages),
        default=_NO_LANGUAGE,
    )
    return (1 if version.languages else 0, -priority)


def suits(version: Version, languages: Sequence[str]) -> bool:
    """Вибрана мова є, або мови ще невідомі; якщо мови відомі й жодної вибраної нема — не підходить."""
    return not version.languages or any(code in languages for code in version.languages)


def order(
    versions: Sequence[Version], languages: Sequence[str], *, tv_dv: bool = True
) -> list[int]:
    """Місця версій, що підходять, найкращі першими; за повної нічиєї — вхідний порядок."""

    def key(index: int) -> tuple[int, ...]:
        version = versions[index]
        return (
            *quality_key(version, tv_dv=tv_dv),
            *language_key(version, languages),
            version.episodes or 0,
        )

    suited = [i for i, version in enumerate(versions) if suits(version, languages)]
    return sorted(suited, key=key, reverse=True)
