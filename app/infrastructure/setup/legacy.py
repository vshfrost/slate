"""Огляд теки старого агента для майстра `slate setup`."""

from pathlib import Path

from application.ports.legacy import LegacyDataError
from application.ports.setup import LegacyFolder
from application.setup.wizard import SetupError
from infrastructure.legacy.files import read_folder


def inspect_folder(folder: str) -> LegacyFolder:
    try:
        data = read_folder(Path(folder))
    except LegacyDataError as error:
        raise SetupError(
            f"{error}. Вкажи теку з файлами старого агента й повтори: slate setup import"
        ) from None
    names = dict.fromkeys(view.who for view in data.views if view.who)
    return LegacyFolder(names=tuple(names), has_waitlist=bool(data.waiting))
