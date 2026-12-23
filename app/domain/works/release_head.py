"""Назва тайтла з назви роздачі: «Severance.S01.1080p.WEB-DL» → «Severance» (чиста функція)."""

import re

# Перше, що в назві роздачі не належить назві тайтла: рік, сезон, роздільність, джерело.
_TAIL = re.compile(
    r"(?:^|[\s._\[(-])(?:(?P<year>(?:19|20)\d{2})|S\d{1,2}(?:E\d+)?|(?:сезон\w*|season)|"
    r"\d{3,4}[pi]|4k|uhd|web[-. ]?dl|web[-. ]?rip|bd[-. ]?rip|blu[-. ]?ray|hdtv|remux)"
    r"(?![0-9A-Za-zА-Яа-яІіЇїЄє])",
    re.IGNORECASE,
)
_SEPARATORS = re.compile(r"[._]+")
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")


def release_head(name: str) -> tuple[str, int | None]:
    """(назва, рік) з назви роздачі; нічого не відрізається, коли назва починається з тайтла без позначок."""
    spaced = _SEPARATORS.sub(" ", name).strip()
    cut = next((m for m in _TAIL.finditer(spaced) if m.start() > 0), None)
    head = spaced if cut is None else spaced[: cut.start()]
    head = head.strip(" -[(")
    year = _YEAR.search(spaced[cut.start() :] if cut is not None else "")
    return head or spaced, int(year[1]) if year else None
