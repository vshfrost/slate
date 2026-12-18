"""Створення тек з правами для slate і qBittorrent."""

import shutil
from pathlib import Path

from application.setup.wizard import SetupError


class LocalFolders:
    def ensure(self, path: str, *, owner: str, group: str, mode: int) -> None:
        folder = Path(path)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            shutil.chown(folder, user=owner, group=group)
        except LookupError as error:
            raise SetupError(
                f"Немає користувача «{owner}» або групи «{group}» ({error}). "
                "Створи їх (slate install — користувача slate) і повтори крок."
            ) from error
        except PermissionError as error:
            raise SetupError(
                f"Немає прав на {path}: запусти slate setup від root ({error})"
            ) from error
        folder.chmod(mode)
