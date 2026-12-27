"""Вибраний тайтл: за ним пошук шукає саме цей твір, а не вгадує його з тексту."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from application.ports.job_queue import JsonValue
from application.ports.media import CatalogUnavailable, TitleCatalog, TitleMatch
from domain.search.errors import CatalogDown
from domain.shared.errors import InvalidValue

NO_TITLE = "Тайтла з таким id нема в каталозі"
NO_KIND = "Вкажи id і тип тайтла"
NO_SEASON = "Сезон є лише в серіалу"
BAD_SEASON = "Сезон — число від 1"
BAD_ID = "id тайтла — число від 1"
CATALOG_DOWN = "Каталог не відповідає. Спробуй пізніше."
PAYLOAD_KEY = "title"  # де вибраний тайтл лежить у даних задачі `search`

type Kind = Literal["movie", "tv"]


@dataclass(frozen=True, slots=True)
class Selection:
    """TMDB id і тип; сезон — лише серіалу, не вказано — найновіший."""

    tmdb_id: int
    kind: Kind
    season: int | None = None

    def __post_init__(self) -> None:
        if self.tmdb_id < 1:
            raise InvalidValue("tmdb_id", BAD_ID)
        if self.season is not None and self.kind != "tv":
            raise InvalidValue("season", NO_SEASON)
        if self.season is not None and self.season < 1:
            raise InvalidValue("season", BAD_SEASON)

    @classmethod
    def parse(
        cls, tmdb_id: int | None, kind: Kind | None, season: int | None = None
    ) -> Selection | None:
        """Вибір із запиту борди: нічого не вказано — пошук лише за текстом; id без типу чи тип без id — відмова."""
        if tmdb_id is None and kind is None:
            if season is not None:
                raise InvalidValue("tmdb_id", NO_KIND)
            return None
        if tmdb_id is None or kind is None:
            raise InvalidValue("tmdb_id", NO_KIND)
        return cls(tmdb_id, kind, season)

    @property
    def reuse(self) -> tuple[str, int, int | None]:
        """Що, окрім налаштувань, робить пошук тим самим: тайтл і сезон, а не текст запиту."""
        return (self.kind, self.tmdb_id, self.season)

    def payload(self) -> dict[str, JsonValue]:
        return {
            PAYLOAD_KEY: {
                "tmdb_id": self.tmdb_id,
                "kind": self.kind,
                "season": self.season,
            }
        }

    @classmethod
    def of_payload(cls, payload: Mapping[str, JsonValue]) -> Selection | None:
        """Вибір із даних задачі; задача, поставлена до цієї можливості, його не має."""
        data = payload.get(PAYLOAD_KEY)
        if not isinstance(data, dict):
            return None
        tmdb_id, kind, season = data["tmdb_id"], data["kind"], data.get("season")
        if type(tmdb_id) is not int or kind not in ("movie", "tv"):
            return None
        return cls(tmdb_id, kind, season if type(season) is int else None)  # type: ignore[arg-type]


@dataclass(frozen=True, slots=True)
class TitleLookup:
    """Перевіряє вибраний тайтл у каталозі, перш ніж пошук стартує."""

    catalog: TitleCatalog

    async def match(self, selection: Selection) -> TitleMatch:
        """Raises: InvalidValue: каталог такого id не знає. CatalogDown: каталог не відповів."""
        try:
            found = await self.catalog.by_id(selection.tmdb_id, selection.kind)
        except CatalogUnavailable as error:
            raise CatalogDown(CATALOG_DOWN) from error
        if found is None:
            raise InvalidValue("tmdb_id", NO_TITLE)
        return found
