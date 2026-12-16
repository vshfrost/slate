"""Файли скачувань на диску, ffmpeg і dovi_tool."""


class FfmpegFiles:
    def __init__(
        self,
        *,
        downloads_dir: str,
        save_path: str,
        ffmpeg: str = "ffmpeg",
        dovi_tool: str = "dovi_tool",
    ) -> None:
        self._downloads_dir = downloads_dir
        self._save_path = save_path
        self._ffmpeg = ffmpeg
        self._dovi_tool = dovi_tool

    async def videos(self, content_path: str) -> list[tuple[str, int]]:
        return []

    async def free_space(self, path: str) -> int:
        return 0

    def has_dovi_tool(self) -> bool:
        return False

    async def remux(self, path: str) -> str:
        return path

    async def convert_dv(self, path: str, frame_rate: str) -> str:
        return path

    async def replace(self, temporary: str, path: str) -> None:
        return None

    async def discard(self, temporary: str) -> None:
        return None
