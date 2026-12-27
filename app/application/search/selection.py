"""Вибраний тайтл: за ним пошук шукає саме цей твір, а не вгадує його з тексту."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class Selection:
    tmdb_id: int
    kind: Literal["movie", "tv"]
    season: int | None = None
