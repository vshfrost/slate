"""Файли скачувань на диску, ffmpeg і dovi_tool.

Шляхи qBittorrent (`save_path`) переводяться в теку, як її бачить worker (`downloads_dir`);
усе поза нею — відмова. Тимчасові файли — приховані, поруч з оригіналом (та сама ФС для rename).
"""

import asyncio
import hashlib
import logging
import shutil
from pathlib import Path, PurePosixPath

from application.ports.remux import RemuxFailed

logger = logging.getLogger(__name__)

_VIDEO = {".mkv", ".mp4", ".m4v", ".mov", ".avi", ".ts", ".m2ts", ".webm"}
_FASTSTART = {".mp4", ".m4v", ".mov"}  # moov на початок
_TIMEOUT = 4 * 3600.0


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
        self._root = str(Path(downloads_dir).resolve())
        self._ffmpeg = ffmpeg
        self._dovi_tool = dovi_tool

    async def videos(self, content_path: str) -> list[tuple[str, int]]:
        return await asyncio.to_thread(self._videos, content_path)

    def _videos(self, content_path: str) -> list[tuple[str, int]]:
        try:
            relative = PurePosixPath(content_path).relative_to(self._save_path)
        except ValueError:
            raise RemuxFailed("шлях торента поза текою скачувань") from None
        try:
            root = Path(self._downloads_dir).resolve()
            path = (root / relative).resolve()
            if not path.is_relative_to(root):
                raise RemuxFailed("шлях торента поза текою скачувань")
            if not path.exists():
                raise RemuxFailed("файл торента не знайдено на диску")
            found = [path] if path.is_file() else sorted(path.rglob("*"))
            return [
                (str(f), f.stat().st_size)
                for f in found
                if f.suffix.lower() in _VIDEO
                and not f.name.startswith(".")
                and f.is_file()
                and f.resolve().is_relative_to(root)
            ]
        except OSError as error:
            raise _failed("файл не прочитати", error) from None

    async def free_space(self, path: str) -> int:
        try:
            usage = await asyncio.to_thread(shutil.disk_usage, Path(path).parent)
        except OSError as error:
            raise _failed("вільне місце невідоме", error) from None
        return usage.free

    def has_dovi_tool(self) -> bool:
        return shutil.which(self._dovi_tool) is not None

    async def remux(self, path: str) -> str:
        temporary = _temporary(path, "remux", Path(path).suffix)
        await self.discard(temporary)
        try:
            await self._ffmpeg_run(
                "-i", f"file:{path}", "-map", "0", "-c", "copy", "-ignore_unknown",
                *_faststart(path), f"file:{temporary}",
            )  # fmt: skip
        except BaseException:
            await self.discard(temporary)
            raise
        return temporary

    async def convert_dv(self, path: str, frame_rate: str) -> str:
        """ffmpeg витягає відеопотік → dovi_tool (режим 2, шар EL відкидається) → ffmpeg збирає."""
        raw = _temporary(path, "dv", ".hevc")
        converted = _temporary(path, "dv81", ".hevc")
        temporary = _temporary(path, "dv", Path(path).suffix)
        rate = ["-framerate", frame_rate] if frame_rate else []
        try:
            await self._ffmpeg_run(
                "-i", f"file:{path}", "-map", "0:v:0", "-c", "copy",
                "-bsf:v", "hevc_mp4toannexb", "-f", "hevc", f"file:{raw}",
            )  # fmt: skip
            await self._run(
                "dovi_tool", self._dovi_tool,
                "-m", "2", "convert", "--discard", "-i", raw, "-o", converted,
            )  # fmt: skip
            await self.discard(raw)
            await self._ffmpeg_run(
                *rate, "-f", "hevc", "-i", f"file:{converted}", "-i", f"file:{path}",
                "-map", "0:v:0", "-map", "1", "-map", "-1:v", "-map_metadata", "1",
                "-map_chapters", "1", "-c", "copy", "-ignore_unknown",
                f"file:{temporary}",
            )  # fmt: skip
        except BaseException:
            await self.discard(temporary)
            raise
        finally:
            await self.discard(raw)
            await self.discard(converted)
        return temporary

    async def replace(self, temporary: str, path: str) -> None:
        def swap() -> None:
            shutil.copymode(path, temporary)
            Path(temporary).replace(path)

        try:
            await asyncio.to_thread(swap)
        except OSError as error:
            raise _failed("файл не замінити", error) from None

    async def discard(self, temporary: str) -> None:
        try:
            await asyncio.to_thread(Path(temporary).unlink, missing_ok=True)
        except OSError as error:
            logger.warning("Тимчасовий файл не прибрано: %s", type(error).__name__)

    async def _ffmpeg_run(self, *args: str) -> None:
        await self._run("ffmpeg", self._ffmpeg, "-nostdin", "-v", "error", "-y", *args)

    async def _run(self, name: str, *command: str) -> None:
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError:
            raise RemuxFailed(f"{name} не запустився") from None
        try:
            async with asyncio.timeout(_TIMEOUT):
                _, err = await process.communicate()
        except TimeoutError:
            raise RemuxFailed(f"{name} не вклався в час") from None
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        if process.returncode != 0:
            # stderr повторює шляхи: людині — лише останній рядок без них.
            lines = err.decode(errors="replace").strip().splitlines()
            tail = lines[-1] if lines else f"код виходу {process.returncode}"
            tail = tail.replace(self._root, "…").removeprefix(f"{name}: ")
            raise RemuxFailed(f"{name}: {tail[-300:]}")


def _temporary(path: str, kind: str, suffix: str) -> str:
    """Коротке ім'я: назва оригіналу з довгим хвостом могла б не вміститись у 255 байт."""
    source = Path(path)
    key = hashlib.sha256(source.name.encode()).hexdigest()[:12]
    return str(source.with_name(f".slate-{kind}-{key}{suffix}"))


def _faststart(path: str) -> list[str]:
    return (
        ["-movflags", "+faststart"] if Path(path).suffix.lower() in _FASTSTART else []
    )


def _failed(what: str, error: OSError) -> RemuxFailed:
    return RemuxFailed(f"{what}: {type(error).__name__}")
