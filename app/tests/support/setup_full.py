"""Майстер `slate setup` з фейками всіх зовнішніх систем, крім Telegram, Prowlarr і Jellyfin: проходи без розмови."""

from dataclasses import dataclass, field
from pathlib import Path

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.network import IpNetwork
from infrastructure.setup.qbittorrent import LocalQBittorrentProfile, QBittorrentWebApi
from infrastructure.setup.torrserver import TorrServerWebApi
from tests.support.setup import (
    FakeFolders,
    FakeIp,
    FakeSystem,
    FakeUfw,
    Session,
)
from tests.support.setup_torrents import FakeQbittorrent, FakeTorrServer


class UnusedLegacy:
    """Старий агент: у загальному проході до нього не доходить; крок `import` лише питає."""

    def inspect(self, folder: str) -> object:
        raise AssertionError("імпорт не мав запускатися")

    def chat_people(self) -> list[object]:
        raise AssertionError("імпорт не мав запускатися")

    def run(self, folder: str, users: object, owner: object) -> str:
        raise AssertionError("імпорт не мав запускатися")


@dataclass
class FullPass:
    root: Path
    ip: FakeIp = field(default_factory=FakeIp)
    folders: FakeFolders = field(default_factory=FakeFolders)
    ufw: FakeUfw = field(default_factory=FakeUfw)
    system: FakeSystem = field(default_factory=FakeSystem)
    qbit: FakeQbittorrent = field(init=False)
    torrserver: FakeTorrServer = field(default_factory=FakeTorrServer)
    passwords: list[str] = field(default_factory=lambda: ["generated-pass-1"])
    handed_out: int = 0

    def __post_init__(self) -> None:
        self.qbit = FakeQbittorrent(self.root / "qbittorrent" / "qBittorrent.conf")
        self.ip.interfaces = [("eth0", "192.168.1.20/24", False)]
        self.ip.default_routes = [("eth0", 100)]

    def _new_password(self) -> str:
        value = self.passwords[min(self.handed_out, len(self.passwords) - 1)]
        self.handed_out += 1
        return value

    def setup(self, session: Session) -> Setup:
        steps = build_steps(
            IpNetwork(self.ip),
            self.folders,
            UfwFirewall(self.ufw),
            qbittorrent=(
                QBittorrentWebApi(
                    urlopen=self.qbit.urlopen,
                    attempts=2,
                    pause=0,
                    sleep=lambda _: None,
                ),
                LocalQBittorrentProfile(
                    str(self.qbit.conf_path), systemctl=self.qbit.systemctl, owner=None
                ),
            ),
            torrserver=TorrServerWebApi(
                urlopen=self.torrserver.urlopen,
                attempts=2,
                pause=0,
                sleep=lambda _: None,
            ),
            new_password=self._new_password,
            system=self.system,
            legacy=UnusedLegacy(),  # type: ignore[arg-type]
        )
        return Setup(steps, session.prompter(), session.settings, session.database)

    def run(self, session: Session, only: str | None = None) -> None:
        try:
            self.setup(session).run(only)
        except SetupError as error:
            session.error = error
