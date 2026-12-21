"""Лоадер `slate install`: у терміналі — анімація й один рядок на крок; поза ним — звичайні рядки."""

import hashlib
import io
import re
import threading
import time
from collections.abc import Sequence

import pytest

from application.install.artifacts import Artifact
from application.install.run import InstallAll, InstallError
from application.ports.host import ArchiveKind
from infrastructure.system.terminal_loader import TerminalLoader, loader_for
from tests.support.host import FakeHost

VERSION = "1.0-test"
SHOW_CURSOR = "\x1b[?25h"
HIDE_CURSOR = "\x1b[?25l"
CONTROL = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
DOWNLOADS: dict[str, tuple[str, ArchiveKind]] = {
    "torrserver": ("TorrServer", "file"),
    "prowlarr": ("Prowlarr", "tar.gz"),
    "flaresolverr": ("FlareSolverr", "tar.gz"),
    "dovi-tool": ("dovi_tool", "tar.gz"),
    "jellyfin-key": ("Jellyfin (ключ репозиторію)", "file"),
}


class TtyStream(io.StringIO):
    def isatty(self) -> bool:
        return True


class CtrlCOnInstall(FakeHost):
    def install_packages(self, names: Sequence[str]) -> None:
        if "ufw" in names:
            raise KeyboardInterrupt
        super().install_packages(names)


def _server(host: FakeHost) -> tuple[FakeHost, dict[str, Artifact]]:
    host.files["/etc/os-release"] = 'ID=debian\nVERSION_ID="13"\n'
    artifacts: dict[str, Artifact] = {}
    for key, (name, archive) in DOWNLOADS.items():
        data = f"bytes of {name}".encode()
        url = f"https://downloads.test/{key}/{VERSION}"
        host.downloads[url] = data
        artifacts[key] = Artifact(
            name, VERSION, url, hashlib.sha256(data).hexdigest(), archive
        )
    return host, artifacts


def _screen(raw: str) -> list[str]:
    """Що лишилося на екрані: кожен рядок — після останнього `\\r`, без керівних кодів."""
    return [line.rsplit("\r", 1)[-1] for line in CONTROL.sub("", raw).split("\n")]


def _frames(raw: str) -> list[str]:
    return re.findall(r"[⠀-⣿]", raw)


def test_running_step_shows_spinner_with_step_number_and_service_name() -> None:
    stream = TtyStream()
    loader = TerminalLoader(stream, interval=None)
    loader.begin("[3/11] FFmpeg")
    assert re.search(r"[⠀-⣿] \[3/11\] FFmpeg", stream.getvalue())


def test_spinner_changes_frame_while_step_runs() -> None:
    stream = TtyStream()
    loader = TerminalLoader(stream, interval=None)
    loader.begin("[3/11] FFmpeg")
    loader.tick()
    loader.tick()
    assert len(set(_frames(stream.getvalue()))) == 3


def test_finished_step_leaves_one_line_with_result() -> None:
    stream = TtyStream()
    loader = TerminalLoader(stream, interval=None)
    loader.begin("[3/11] FFmpeg")
    loader.tick()
    loader.finish("[3/11] FFmpeg", "готово")
    loader.close()
    assert _screen(stream.getvalue()) == ["[3/11] FFmpeg: готово", ""]


def test_full_install_leaves_one_line_per_step_with_done_or_skipped() -> None:
    host, artifacts = _server(FakeHost())
    host.packages.add("ffmpeg")
    stream = TtyStream()
    InstallAll(
        host,
        lambda _: None,
        lambda: "pw",
        artifacts,
        loader=TerminalLoader(stream, interval=None),
    ).execute()
    lines = _screen(stream.getvalue())
    assert [line.split("]")[0] for line in lines[:-1]] == [
        f"[{n}/11" for n in range(1, 12)
    ]
    assert "[2/11] PostgreSQL: готово" in lines
    assert "[3/11] FFmpeg: пропущено" in lines
    assert "[11/11] Jellyfin: готово" in lines


def test_failed_step_stops_animation_shows_cursor_and_keeps_error_visible() -> None:
    host, artifacts = _server(FakeHost())
    host.broken_packages["ufw"] = "apt-get завершилась з кодом 100"
    stream = TtyStream()
    with pytest.raises(InstallError) as error:
        InstallAll(
            host,
            lambda _: None,
            lambda: "pw",
            artifacts,
            loader=TerminalLoader(stream, interval=0.005),
        ).execute()
    raw = stream.getvalue()
    assert "[6/11] ufw: помилка\n" in CONTROL.sub("", raw)
    assert raw.rfind(SHOW_CURSOR) > raw.rfind(HIDE_CURSOR) >= 0
    assert _screen(raw)[-1] == ""
    assert "apt-get завершилась з кодом 100" in str(error.value)
    settled = len(raw)
    time.sleep(0.03)
    assert len(stream.getvalue()) == settled
    assert threading.active_count() == 1


def test_ctrl_c_during_step_stops_animation_and_shows_cursor() -> None:
    host, artifacts = _server(CtrlCOnInstall())
    stream = TtyStream()
    with pytest.raises(KeyboardInterrupt):
        InstallAll(
            host,
            lambda _: None,
            lambda: "pw",
            artifacts,
            loader=TerminalLoader(stream, interval=0.005),
        ).execute()
    raw = stream.getvalue()
    assert raw.rfind(SHOW_CURSOR) > raw.rfind(HIDE_CURSOR) >= 0
    assert _screen(raw)[-1] == ""
    settled = len(raw)
    time.sleep(0.03)
    assert len(stream.getvalue()) == settled
    assert threading.active_count() == 1


def test_closed_background_loader_writes_nothing_more() -> None:
    stream = TtyStream()
    loader = TerminalLoader(stream, interval=0.005)
    loader.begin("[1/11] Крок")
    # Чекаємо другий кадр: на завантаженій машині потік анімації може стартувати не одразу.
    deadline = time.monotonic() + 5
    while len(set(_frames(stream.getvalue()))) < 2 and time.monotonic() < deadline:
        time.sleep(0.005)
    assert len(set(_frames(stream.getvalue()))) > 1
    loader.close()
    settled = len(stream.getvalue())
    time.sleep(0.03)
    assert len(stream.getvalue()) == settled
    assert stream.getvalue().endswith(SHOW_CURSOR)


def test_output_to_file_or_pipe_has_no_loader() -> None:
    assert loader_for(io.StringIO(), "xterm") is None


def test_dumb_terminal_has_no_loader() -> None:
    assert loader_for(TtyStream(), "dumb") is None


def test_real_terminal_gets_loader() -> None:
    assert isinstance(loader_for(TtyStream(), "xterm"), TerminalLoader)


def test_without_loader_progress_is_plain_lines_without_control_characters() -> None:
    host, artifacts = _server(FakeHost())
    progress: list[str] = []
    loader = loader_for(io.StringIO(), "xterm")
    InstallAll(host, progress.append, lambda: "pw", artifacts, loader=loader).execute()
    assert "[3/11] FFmpeg: встановлюю" in progress
    assert "[3/11] FFmpeg: готово" in progress
    assert not [line for line in progress if re.search(r"[\x00-\x1f\x7f]", line)]
