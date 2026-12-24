"""Майстер `slate setup` і `slate tv` з фейками: Jellyfin, служби systemd, мережа, ufw — без розмови й мережі."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from application.ports.setup import LidPower
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.jellyfin import JellyfinApi
from infrastructure.setup.network import IpNetwork
from tests.support.setup import FakeFolders, FakeIp, FakeUfw, Session
from tests.support.setup_jellyfin import FakeJellyfinServer


@dataclass
class FakeLauncher:
    """Юніти systemd: що перезапускали й по порядку; `failing` — юніт → чому не запустився."""

    restarted: list[str] = field(default_factory=list)
    failing: dict[str, str] = field(default_factory=dict)
    active: set[str] = field(default_factory=set)
    stopped: list[str] = field(default_factory=list)
    enabled: list[str] = field(default_factory=list)

    def enable(self, unit: str) -> None:
        self.enabled.append(unit)

    def restart(self, unit: str) -> str | None:
        self.restarted.append(unit)
        problem = self.failing.get(unit)
        if problem is None:
            self.active.add(unit)
        return problem

    def is_active(self, unit: str) -> bool:
        return unit in self.active

    def stop(self, unit: str) -> None:
        self.stopped.append(unit)
        self.active.discard(unit)


def sequence(values: list[str]) -> Callable[[], str]:
    """Генератор, який віддає значення по черзі, а потім останнє."""
    given = {"count": 0}

    def next_value() -> str:
        value = values[min(given["count"], len(values) - 1)]
        given["count"] += 1
        return value

    return next_value


@dataclass
class TvPass:
    """Загальний прохід майстра: мережа, теки, фаєрвол, Jellyfin, (кришка), запуск і підсумок."""

    root: Path
    jellyfin: FakeJellyfinServer = field(default_factory=FakeJellyfinServer)
    ip: FakeIp = field(default_factory=FakeIp)
    folders: FakeFolders = field(default_factory=FakeFolders)
    ufw: FakeUfw = field(default_factory=FakeUfw)
    launcher: FakeLauncher = field(default_factory=FakeLauncher)
    admin_passwords: list[str] = field(default_factory=lambda: ["admin-generated"])
    pins: list[str] = field(default_factory=lambda: ["482915"])
    power: LidPower | None = None

    def __post_init__(self) -> None:
        self.ip.interfaces = [("eth0", "192.168.1.20/24", False)]
        self.ip.default_routes = [("eth0", 100)]

    def setup(self, session: Session) -> Setup:
        steps = build_steps(
            IpNetwork(self.ip),
            self.folders,
            UfwFirewall(self.ufw),
            jellyfin=JellyfinApi(urlopen=self.jellyfin.urlopen),
            new_password=sequence(self.admin_passwords),
            new_pin=sequence(self.pins),
            launcher=self.launcher,
            power=self.power,
        )
        return Setup(steps, session.prompter(), session.settings, session.database)

    def run(self, session: Session, only: str | None = None) -> None:
        try:
            self.setup(session).run(only)
        except SetupError as error:
            session.error = error
