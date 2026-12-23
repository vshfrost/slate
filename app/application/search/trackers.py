"""Вимкнені трекери: їхніх роздач нема у видачі. У Prowlarr трекер лишається."""

from dataclasses import dataclass

from application.ports.media import ReleaseIndex
from application.settings.desk import CurrentSettings
from domain.search.releases import FoundRelease


def is_disabled(indexer: str, disabled: frozenset[str]) -> bool:
    return indexer.casefold() in {name.casefold() for name in disabled}


@dataclass(frozen=True, kw_only=True)
class EnabledTrackers:
    """Індексатор без вимкнених трекерів. Трекер, якого немає в списку вимкнених (зокрема новий), увімкнений."""

    index: ReleaseIndex
    settings: CurrentSettings

    async def search(self, query: str) -> list[FoundRelease]:
        found = await self.index.search(query)
        disabled = (await self.settings.current()).disabled_trackers
        if not disabled:
            return found
        return [r for r in found if not is_disabled(r.indexer, disabled)]
