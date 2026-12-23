"""Вимкнені трекери: їхніх роздач нема у видачі. У Prowlarr трекер лишається."""

from dataclasses import dataclass

from application.ports.media import ReleaseIndex
from application.settings.desk import CurrentSettings
from domain.search.releases import FoundRelease


@dataclass(frozen=True, kw_only=True)
class EnabledTrackers:
    index: ReleaseIndex
    settings: CurrentSettings

    async def search(self, query: str) -> list[FoundRelease]:
        raise NotImplementedError
