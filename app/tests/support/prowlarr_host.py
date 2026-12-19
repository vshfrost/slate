"""Служба Prowlarr на сервері для BDD: `systemctl` і `config.xml` поруч із фейковим API."""

import re
from dataclasses import dataclass, field
from pathlib import Path

from tests.support.prowlarr import FakeProwlarrApi

API_KEY = "prowlarr-key-0001"
_BIND = re.compile(r"<BindAddress>([^<]*)</BindAddress>")


def write_config(path: Path, *, bind: str | None, key: str = API_KEY) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tag = "" if bind is None else f"<BindAddress>{bind}</BindAddress>"
    path.write_text(f"<Config><Port>9696</Port>{tag}<ApiKey>{key}</ApiKey></Config>")


def bind_in(path: Path) -> str:
    found = _BIND.search(path.read_text())
    return found.group(1) if found else "*"


@dataclass
class FakeProwlarrService:
    """`systemctl restart prowlarr`: Prowlarr підхоплює адресу з `config.xml`; `fails` — служба не піднімається."""

    api: FakeProwlarrApi
    config_path: Path
    fails: bool = False
    calls: list[list[str]] = field(default_factory=list)

    def __call__(self, args: list[str]) -> str:
        self.calls.append(args)
        assert args[0] == "restart", f"неочікувана команда systemctl: {args}"
        assert args[1] in {"prowlarr", "prowlarr.service"}
        self.api.listening = bind_in(self.config_path)
        self.api.down = self.fails
        return ""

    @property
    def restarts(self) -> int:
        return len(self.calls)
