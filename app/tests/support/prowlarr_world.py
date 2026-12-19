"""Світ для сценаріїв `slate prowlarr`: файл налаштувань, Prowlarr, ufw і запуски команди."""

from dataclasses import dataclass, field
from pathlib import Path

from application.prowlarr_access.run import AccessResult, ProwlarrDoor
from infrastructure.setup.env_file import EnvFile
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.prowlarr import ProwlarrSetup
from tests.support.prowlarr import FakeProwlarrApi
from tests.support.prowlarr_host import API_KEY, FakeProwlarrService, write_config
from tests.support.setup import FakeUfw

LOGIN = "slate"


@dataclass
class World:
    root: Path
    api: FakeProwlarrApi = field(default_factory=lambda: FakeProwlarrApi(API_KEY))
    ufw: FakeUfw = field(default_factory=FakeUfw)
    root_user: bool = True
    results: list[AccessResult] = field(default_factory=list)
    service: FakeProwlarrService = field(init=False)

    def __post_init__(self) -> None:
        self.service = FakeProwlarrService(self.api, self.config_path)

    @property
    def config_path(self) -> Path:
        return self.root / "prowlarr" / "config.xml"

    @property
    def env_path(self) -> Path:
        return self.root / "slate.env"

    def close_prowlarr(self) -> None:
        write_config(self.config_path, bind="127.0.0.1")
        self.api.listening = "127.0.0.1"
        self.api.set_own_login(LOGIN, "")

    def door(self) -> ProwlarrDoor:
        return ProwlarrDoor(
            EnvFile(self.env_path),
            ProwlarrSetup(
                self.config_path,
                urlopen=self.api.urlopen,
                systemctl=self.service,
                sleep=lambda _seconds: None,
                attempts=2,
            ),
            UfwFirewall(self.ufw),
            is_root=lambda: self.root_user,
        )

    def run(self, command: str) -> AccessResult:
        door = self.door()
        result = door.close() if command.endswith("--close") else door.open()
        self.results.append(result)
        return result
