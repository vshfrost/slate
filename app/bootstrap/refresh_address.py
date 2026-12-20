"""`python -m bootstrap.refresh_address`: слідкує за IP сервера (юніт `slate-address.timer`, від root)."""

import sys
from pathlib import Path

from application.install.services import ENV_FILE
from application.setup.address import RefreshAddress
from application.setup.wizard import SetupError
from infrastructure.setup.env_file import EnvFile
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.jellyfin_refresh import JellyfinLibraryRefresh
from infrastructure.setup.network import IpNetwork
from infrastructure.setup.strm import LocalStrmFiles
from infrastructure.update.systemd import SystemdServices


def _say(text: str) -> None:
    print(text, flush=True)  # noqa: T201 — потрапляє в журнал journald


def main(env_file: str = ENV_FILE) -> int:
    try:
        RefreshAddress(
            IpNetwork(),
            EnvFile(Path(env_file)),
            LocalStrmFiles(),
            UfwFirewall(),
            SystemdServices(),
            JellyfinLibraryRefresh(),
            _say,
        ).execute()
    except SetupError as error:
        print(f"Помилка: {error}", file=sys.stderr)  # noqa: T201 — журнал journald
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
