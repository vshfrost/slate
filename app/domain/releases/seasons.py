"""Сезон і кількість серій за назвою роздачі (чисті функції без мережі й запису)."""

import re

SEASON = re.compile(
    r"(?:\bS(\d{1,2})(?!\d)|(?:сезон\w*|season)\s*(\d{1,2}))", re.IGNORECASE
)
_SEASON_WORD = re.compile(
    r"(?:сезон\w*|season)\s*\d+(?:\s*(?:[-–—]|з|из|of)\s*\d+)?", re.IGNORECASE
)
_OF = r"(?<!\w)(?:з|из|of)(?!\w)|(?<=\d)/(?=\d)"  # «/» лише впритул до цифр: «8/12», не «12 / 2026»
_EP_WORD = r"(?:сер\w*|эп\w*|ep\w*)?"
_TOTAL = r"(\d+)(?!\d|[pik]\b)"  # «265/2160p», «1/1080i», «x/4K» — кодек і роздільність, не «з»
_RANGE_OF = re.compile(
    rf"(\d+)\s*[-–—]\s*(\d+)\s*{_EP_WORD}\s*(?:{_OF})\s*{_TOTAL}", re.IGNORECASE
)
_SINGLE_OF = re.compile(
    rf"(?<![\d-])(\d+)\s*{_EP_WORD}\s*(?:{_OF})\s*{_TOTAL}", re.IGNORECASE
)


def title_episodes(title: str) -> tuple[int, int] | None:
    """(є, всього) з назви: «1-5 з 10», «[1-8 из 12]», «S01E01-05 of 10»; «5 из 12» = є 5."""
    text = _SEASON_WORD.sub(" ", title)
    m = _RANGE_OF.search(text)
    if m:
        first, last, total = int(m[1]), int(m[2]), int(m[3])
        return (last - first + 1, total) if last >= first else None
    m = _SINGLE_OF.search(text)
    return (int(m[1]), int(m[2])) if m else None


def season_of(title: str) -> int:
    """Номер сезону з назви; 1, коли його не названо."""
    m = SEASON.search(title)
    return int(m[1] or m[2]) if m else 1
