"""Порт ffprobe: читає заголовки файлу за адресою потоку."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol


class ProbeFailed(Exception):
    """ffprobe не прочитав файл. Текст без адрес і ключів."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ProbeData:
    info: Mapping[str, Any]  # JSON `ffprobe -show_format -show_streams`
    moov_at_end: bool = False
    interleave_gap: int | None = None  # байти між відео й аудіо в одному місці часу


class FileProbe(Protocol):
    async def probe(self, url: str, within: float) -> ProbeData: ...
