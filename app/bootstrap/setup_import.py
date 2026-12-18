"""Імпорт зі старого агента для майстра `slate setup`: база й `bootstrap.import_legacy` (docs/import.md)."""

from collections.abc import Mapping

from application.ports.media import TitleCatalog
from application.ports.setup import ChatPerson, LegacyFolder


class LegacyImporter:
    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        *,
        catalog: TitleCatalog | None = None,
    ) -> None:
        self._env = env
        self._catalog = catalog

    def inspect(self, folder: str) -> LegacyFolder:
        raise NotImplementedError

    def chat_people(self) -> list[ChatPerson]:
        raise NotImplementedError

    def run(
        self, folder: str, users: Mapping[str, str], waitlist_owner: str | None
    ) -> str:
        raise NotImplementedError
