"""Фейковий імпорт для кроку `import` майстра: люди чату задані, запуски записуються."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from application.ports.setup import ChatPerson, LegacyFolder
from infrastructure.setup.legacy import inspect_folder


@dataclass
class Launch:
    folder: str
    users: Mapping[str, str]
    waitlist_owner: str | None


@dataclass
class FakeLegacyImport:
    people: list[ChatPerson] = field(default_factory=list)
    launches: list[Launch] = field(default_factory=list)

    def inspect(self, folder: str) -> LegacyFolder:
        return inspect_folder(folder)

    def chat_people(self) -> list[ChatPerson]:
        return self.people

    def run(
        self, folder: str, users: Mapping[str, str], waitlist_owner: str | None
    ) -> str:
        self.launches.append(Launch(folder, dict(users), waitlist_owner))
        return "- історія переглянутого: перенесено 0, вже було 0"
