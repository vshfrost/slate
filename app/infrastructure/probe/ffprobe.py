"""ffprobe за адресою потоку: заголовки, порядок боксів MP4 і позиції пакетів. Нічого не пише.

stderr ffprobe повторює адресу джерела, тому в помилки й лог він не потрапляє.
"""

import asyncio
import json
import re
from typing import Any

from application.ports.probe import ProbeData, ProbeFailed
from domain.releases.file_check import (
    SAMPLE_SECONDS,
    interleave_gap,
    sample_starts,
)

_TOP_LEVEL_BOX = re.compile(r"type:'(\w+)' parent:'root'")


class Ffprobe:
    def __init__(
        self,
        *,
        executable: str = "ffprobe",
        # Типово лише мережеві протоколи потоку: не file:, concat: тощо.
        protocols: str = "http,https,tcp,tls,crypto",
    ) -> None:
        self._executable = executable
        self._protocols = protocols

    async def probe(self, url: str, within: float) -> ProbeData:
        try:
            async with asyncio.timeout(within):
                return await self._probe(url)
        except TimeoutError:
            raise ProbeFailed(f"ffprobe не вклався в {within:.0f} с") from None

    async def _probe(self, url: str) -> ProbeData:
        out, _ = await self._run(
            "error", "-of", "json", "-show_format", "-show_streams", "-i", url
        )
        info = _json(out)
        if not info.get("streams"):
            raise ProbeFailed("у файлі немає доріжок")
        moov_at_end = False
        if "mov" in str((info.get("format") or {}).get("format_name", "")):
            _, trace = await self._run("trace", "-show_format", "-i", url)
            boxes = _TOP_LEVEL_BOX.findall(trace)
            moov_at_end = (
                "moov" in boxes
                and "mdat" in boxes
                and boxes.index("mdat") < boxes.index("moov")
            )
        starts = sample_starts(info)
        intervals = ",".join(f"{start}%+{SAMPLE_SECONDS}" for start in starts)
        out, _ = await self._run(
            "error",
            "-show_entries",
            "packet=stream_index,pts_time,pos",
            "-read_intervals",
            intervals,
            "-of",
            "json",
            "-i",
            url,
        )
        return ProbeData(
            info=info,
            moov_at_end=moov_at_end,
            interleave_gap=interleave_gap(
                info, _json(out).get("packets") or [], starts
            ),
        )

    async def _run(self, level: str, *args: str) -> tuple[str, str]:
        try:
            process = await asyncio.create_subprocess_exec(
                self._executable,
                "-v",
                level,
                "-protocol_whitelist",
                self._protocols,
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError:
            raise ProbeFailed("ffprobe не запустився") from None
        try:
            out, err = await process.communicate()
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        if process.returncode != 0:
            raise ProbeFailed("ffprobe не прочитав файл")
        return out.decode(errors="replace"), err.decode(errors="replace")


def _json(output: str) -> dict[str, Any]:
    try:
        data = json.loads(output)
    except ValueError:
        raise ProbeFailed("ffprobe повернув не JSON") from None
    if not isinstance(data, dict):
        raise ProbeFailed("ffprobe повернув не JSON")
    return data
