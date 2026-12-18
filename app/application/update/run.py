"""`slate update`: знайти реліз, перевірити суму, поставити поруч, перемкнути, мігрувати, перезапустити."""

from dataclasses import dataclass
from typing import Literal

from application.ports.updates import ReleaseFeed, ReleaseStore, Services

Status = Literal[
    "up_to_date",
    "updated",
    "checksum_mismatch",
    "migration_failed",
    "not_found",
    "not_installed",
]


@dataclass(frozen=True)
class UpdateResult:
    status: Status
    text: str


class UpdateSlate:
    def __init__(
        self, feed: ReleaseFeed, store: ReleaseStore, services: Services
    ) -> None:
        self._feed = feed
        self._store = store
        self._services = services

    def execute(self, version: str | None = None) -> UpdateResult:
        return UpdateResult("not_installed", "")
