"""Назви роздач Dune: Part Two з реальних трекерів і збирач рядків для сортування."""

from domain.releases.quality_sort import RankedRow
from domain.releases.release_parse import parse_release

GB = 10**9
RT, TL = "RuTracker", "Toloka"

RT_REMUX = (
    "Дюна: Часть вторая / Dune: Part Two [2024, США, Канада, боевик, приключения, драма, "
    "UHD BDRemux 2160p, HDR10, Dolby Vision] 4x Dub (Bravo Records Georgia, RHS, Jaskier, HDrezka) "
    "+ 3x MVO + AVO + VO + Dub Ukr + Original Eng"
)
RT_WEB_PLUS = (
    "Дюна: Часть вторая / Dune: Part Two [2024, США, Канада, фантастика, WEB-DL 2160p, HDR10+, "
    "Dolby Vision] Dub (Bravo Records Georgia, RHS, Jaskier, HDrezka) + AVO + (Ukr) + Original (Eng) + )"
)
RT_DV_TV = (
    "Дюна: Часть вторая / Dune: Part Two [2024, США, Канада, фантастика, боевик, драма, приключения, "
    "WEB-DL 2160p, Dolby Vision TV] 4x Dub (Movie Dubbing, Red Head Sound, Jaskier, HDRezka Studio) "
    "+ 3x MVO + 2x AVO + ) + Original (Eng)"
)
RT_SDR = (
    "Дюна: Часть вторая / Dune: Part Two [2024, США, Канада, фантастика, боевик, драма, WEB-DL 2160p, SDR] "
    "Dub (Bravo Records Georgia, RHS, Jaskier, HDrezka) + AVO + Original (Eng) + )"
)
RT_SDR_UA = (
    "Дюна: Часть вторая / Dune: Part Two [2024, США, Канада, фантастика, боевик, драма, WEB-DL 2160p, SDR] "
    "Dub + Dub Ukr + Original (Eng)"
)
TL_REMUX_P7 = "Dune: Part Two (2024) UHD BDRemux 4K 2160p HDR10 Dolby Vision P7 H.265 2xUkr/Eng | Sub Ukr/Eng"
TL_WEB = "Dune: Part Two (2024) WEB-DL 4K 2160p HDR10 Dolby Vision H.265 2xUkr/Eng | Sub 2xUkr/Eng"
TL_1080 = "Dune: Part Two (2024) BDRemux 1080p 2xUkr/Eng | Sub Ukr/Eng"
WEB_1080 = "Dune: Part Two (2024) WEB-DL 1080p 2xUkr/Eng | Sub Ukr/Eng"
WEB_720 = "Dune: Part Two (2024) WEB-DL 720p 2xUkr/Eng"
HDTV_480 = "Dune: Part Two (2024) HDTV 480p"

# (назва, ГБ, сідери, трекер) — сім 4K-роздач; навмисно не в очікуваному порядку.
DUNE_4K: list[tuple[str, float, int, str]] = [
    (RT_SDR, 23.3, 100, RT),
    (TL_REMUX_P7, 65.2, 80, TL),
    (RT_SDR_UA, 18.7, 16, RT),
    (RT_REMUX, 69.3, 382, RT),
    (RT_DV_TV, 38.5, 63, RT),
    (TL_WEB, 30.9, 53, TL),
    (RT_WEB_PLUS, 34.8, 325, RT),
]


def ranked(title: str, size_gb: float, seeders: int, tracker: str = RT) -> RankedRow:
    return RankedRow(parse_release(title, tracker), seeders, round(size_gb * GB))
