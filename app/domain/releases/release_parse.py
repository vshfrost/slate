"""Розбір назви роздачі: роздільність, джерело, HDR, профіль Dolby Vision, звук, українська доріжка.

Чиста функція без мережі й запису.
"""

import re
from dataclasses import dataclass
from typing import Literal

type Resolution = Literal["2160p", "1080p", "720p", "other"]
type Source = Literal["cam", "remux", "web-dl", "webrip", "bdrip", "hdtv", "other"]
type Hdr = Literal["HDR10+", "HDR10", "SDR"]
type DvProfile = Literal["P5", "P7", "P8"]


@dataclass(frozen=True, slots=True)
class ParsedRelease:
    """`hdr is None` — лише Dolby Vision, без HDR10-шару.

    `dv_profile_inferred` — профіль у назві не названо, його припущено за джерелом.
    """

    res: Resolution
    source: Source
    hdr: Hdr | None
    dv_profile: DvProfile | None
    dv_profile_inferred: bool
    audio: str
    ua_audio: bool


_I = re.IGNORECASE
_RES: list[tuple[re.Pattern[str], Resolution]] = [
    (re.compile(r"\b(2160p|4k)\b", _I), "2160p"),
    (re.compile(r"\b1080p\b", _I), "1080p"),
    (re.compile(r"\b720p\b", _I), "720p"),
    # Слово UHD — лише коли роздільності не названо.
    (re.compile(r"\buhd\b", _I), "2160p"),
]
# Екранки (запис із залу чи екранна копія) — перші: «HDCAM WEB-DL» у назві все одно екранка.
_CAM = re.compile(
    r"\b(?:hd)?cam(?:rip)?\b|\b(?:hd)?ts\b|\b(?:hd)?tc\b|\btelesync\b|\btelecine\b|\bscr\b",
    _I,
)
# remux — підрядок, бо «BDRemux» без межі слова. Порядок важливий: remux раніше за bdrip/web.
_SOURCE: list[tuple[re.Pattern[str], Source]] = [
    (_CAM, "cam"),
    (re.compile(r"remux", _I), "remux"),
    (re.compile(r"\bweb[-. ]?dl\b", _I), "web-dl"),
    (re.compile(r"\bweb[-. ]?rip\b", _I), "webrip"),
    (re.compile(r"\b(bdrip|brrip)\b", _I), "bdrip"),
    (re.compile(r"\bhdtv\b", _I), "hdtv"),
]
_HDR10P = re.compile(r"\bhdr10\+|\bhdr10plus\b", _I)
_HDR10 = re.compile(r"\bhdr(10)?\b", _I)
_SDR = re.compile(r"\bsdr\b", _I)
_DV = re.compile(r"dolby\s*vision|\bdv\b|\bdovi\b", _I)
_PROFILES: list[tuple[re.Pattern[str], DvProfile]] = [
    (re.compile(r"\bp5\b|profile\s*5\b|dolby\s*vision\s*tv\b|\bdv\s*tv\b", _I), "P5"),
    (re.compile(r"\bp7\b|profile\s*7\b", _I), "P7"),
    (re.compile(r"\bp8\b|profile\s*8\b", _I), "P8"),
]
_HYBRID = re.compile(r"\bhybrid\b", _I)
_AUDIO = [
    (re.compile(r"truehd", _I), "TrueHD"),
    (re.compile(r"atmos", _I), "Atmos"),
    (re.compile(r"dts-?hd[ .-]?ma", _I), "DTS-HD MA"),
    (re.compile(r"dd\+|\bddp|e-?ac-?3", _I), "DD+"),
]
_SUBS = re.compile(r"\bsubs?\b[^|\[\]()]*", _I)  # «Sub Ukr/Eng» — субтитри, не доріжка
_UKR = re.compile(r"\bukr(?!aine)|\bукр(?!аин)", _I)


def _first[L](rules: list[tuple[re.Pattern[str], L]], title: str) -> L | None:
    return next((label for rx, label in rules if rx.search(title)), None)


def parse_release(title: str, tracker: str = "") -> ParsedRelease:
    res = _first(_RES, title) or "other"
    source = _first(_SOURCE, title) or "other"

    # Явний профіль завжди означає DV; «Hybrid» без згадки DV — ні.
    profile = _first(_PROFILES, title)
    if profile is None and _HYBRID.search(title) and _DV.search(title):
        profile = "P8"
    has_dv = bool(_DV.search(title)) or profile is not None
    inferred = has_dv and profile is None
    if inferred:
        profile = "P7" if source == "remux" else "P8"

    hdr: Hdr | None
    if _HDR10P.search(title):
        hdr = "HDR10+"
    elif _HDR10.search(title):
        hdr = "HDR10"
    elif _SDR.search(title) or not has_dv:
        hdr = "SDR"
    else:
        hdr = None  # лише Dolby Vision, без HDR10-шару

    audio = " ".join(label for rx, label in _AUDIO if rx.search(title))
    ua = "toloka" in tracker.lower() or bool(_UKR.search(_SUBS.sub("", title)))
    return ParsedRelease(res, source, hdr, profile, inferred, audio, ua)
