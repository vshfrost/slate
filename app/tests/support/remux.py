"""Фейки авторемуксу: підроблені ffmpeg і dovi_tool (скрипти) та ffprobe за вмістом файлу."""

import json
import stat
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

from application.ports.probe import ProbeData, ProbeFailed
from tests.support.torrents import stream

# Вміст файлу каже «ffprobe», що це: original, remuxed чи dv81.
_TOOL = """#!{python}
import json, pathlib, sys, time

root = pathlib.Path({root!r})
args = sys.argv[1:]
with (root / "calls.jsonl").open("a") as log:
    log.write(json.dumps([{name!r}, *args]) + "\\n")
if (root / "{name}.fail").exists():
    sys.stderr.write("{name}: Invalid data found\\n")
    sys.exit(1)
if (root / "hold").exists():
    deadline = time.monotonic() + 20
    while not (root / "go").exists() and time.monotonic() < deadline:
        time.sleep(0.02)
if {name!r} == "dovi_tool":
    pathlib.Path(args[args.index("-o") + 1]).write_bytes(b"dv81")
else:
    out = pathlib.Path(args[-1].removeprefix("file:"))
    inputs = [args[i + 1] for i, a in enumerate(args) if a == "-i"]
    first = pathlib.Path(inputs[0].removeprefix("file:")).read_bytes()
    out.write_bytes(b"dv81" if first == b"dv81" else b"remuxed")
"""


@dataclass
class Tools:
    """Тека з підробленими програмами й журналом їхніх викликів."""

    root: Path

    def __post_init__(self) -> None:
        for name in ("ffmpeg", "dovi_tool"):
            script = self.root / name
            script.write_text(
                _TOOL.format(python=sys.executable, root=str(self.root), name=name)
            )
            script.chmod(script.stat().st_mode | stat.S_IXUSR)

    def path(self, name: str) -> str:
        return str(self.root / name)

    def calls(self, name: str) -> list[list[str]]:
        log = self.root / "calls.jsonl"
        if not log.exists():
            return []
        rows = [json.loads(line) for line in log.read_text().splitlines()]
        return [row[1:] for row in rows if row[0] == name]

    def fail(self, name: str) -> None:
        (self.root / f"{name}.fail").touch()

    def hold(self) -> None:
        (self.root / "hold").touch()

    def release(self) -> None:
        (self.root / "go").touch()


def _read(path: str) -> bytes:
    return Path(path).read_bytes()


@dataclass
class ContentProbe:
    """Відповідь ffprobe про файл за його вмістом."""

    moov_at_end: bool = False
    interleave_gap: int | None = None
    dv_profile: int | None = None
    still_bad: bool = False  # ремукс не прибрав проблему
    lost_audio: bool = False
    failing: bool = False
    probed: list[str] = field(default_factory=list)
    on_probe: Callable[[], Awaitable[None]] | None = None

    async def probe(self, url: str, within: float) -> ProbeData:
        self.probed.append(url)
        if self.on_probe is not None:
            await self.on_probe()
        content = _read(url)
        if self.failing:
            raise ProbeFailed("ffprobe не прочитав файл")
        original = content == b"original"
        profile = 8 if content == b"dv81" else self.dv_profile
        side = (
            []
            if profile is None
            else [
                {
                    "side_data_type": "DOVI configuration record",
                    "dv_profile": profile,
                }
            ]
        )
        streams = [
            stream("video", 0, "hevc", side_data_list=side, r_frame_rate="24000/1001"),
            stream("audio", 1, "eac3", tags={"language": "ukr"}),
        ]
        if self.lost_audio and not original:
            streams.pop()
        bad = original or self.still_bad
        return ProbeData(
            info={"streams": streams, "format": {"duration": "9600.0"}},
            moov_at_end=self.moov_at_end and bad,
            interleave_gap=self.interleave_gap if bad else None,
        )
