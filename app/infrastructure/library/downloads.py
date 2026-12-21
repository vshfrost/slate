"""Тека скачувань на диску."""


class FilesystemDownloadsFolder:
    def __init__(self, root: str) -> None:
        raise NotImplementedError

    async def keep_scanned(self) -> None:
        raise NotImplementedError
