"""Назва торента slate для `/now`: назви, сезон, рік і опис якості.

Назву складає `domain/releases/stream_title.py`: «UA / EN · S01 · 2021 · 4K Dolby Vision · Remux · UA».
Назва не за цим шаблоном (чужий торент) лишається як є.
"""

import re
from dataclasses import dataclass

NBSP = " "
_SEASON = re.compile(r"S\d{2}(?:–S\d{2})?")
_YEAR = re.compile(r"\d{4}")
_UNIT = re.compile(r"(?<=\d) (?=(?:ГБ|МБ/с|хв|год)(?!\w))")


@dataclass(frozen=True, slots=True)
class Title:
    name: str
    other: str = ""  # друга назва (англійська), якщо є
    season: str = ""
    year: str = ""
    details: tuple[str, ...] = ()  # якість, джерело, «UA»

    @property
    def short(self) -> str:
        """«Severance, S01, 2022» — підпис у списку."""
        return ", ".join(p for p in (self.name, self.season, self.year) if p)

    @property
    def full(self) -> str:
        """«Severance (S01, 2022)» — заголовок картки."""
        extra = ", ".join(p for p in (self.season, self.year) if p)
        return f"{self.name} ({extra})" if extra else self.name


def parse(raw: str) -> Title:
    head, *rest = raw.split(" · ")
    names = [n.strip() for n in head.split(" / ", 1)]
    seasons: list[str] = []
    years: list[str] = []
    details: list[str] = []
    for part in rest:
        if _SEASON.fullmatch(part):
            seasons.append(part)
        elif _YEAR.fullmatch(part):
            years.append(part)
        else:
            details.append(part.replace("Dolby Vision", "DV"))
    return Title(
        name=names[0] or raw,
        other=names[1] if len(names) > 1 else "",
        season=seasons[0] if seasons else "",
        year=years[0] if years else "",
        details=tuple(details),
    )


def together(text: str) -> str:
    """Число й одиниця («10 ГБ», «5,0 МБ/с», «10 хв») не розриваються між рядками."""
    return _UNIT.sub(NBSP, text)
