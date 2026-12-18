"""Створення тек з правами для slate і qBittorrent."""


class LocalFolders:
    def ensure(self, path: str, *, owner: str, group: str, mode: int) -> None:
        raise NotImplementedError
