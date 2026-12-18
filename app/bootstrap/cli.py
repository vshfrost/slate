"""Команда `slate`."""

import argparse
import secrets
import sys
from importlib.metadata import version

from application.install.run import InstallAll, InstallError
from application.install.services import (
    ENV_FILE,
    ChatChannel,
    InstallServices,
    channel_from_env,
)
from infrastructure.system.host import LinuxHost

_PASSWORD_BYTES = 24


def _say(text: str) -> None:
    print(text, flush=True)  # noqa: T201 — вивід команди


def _install(channel: ChatChannel | None, *, slate_only: bool) -> int:
    host = LinuxHost()
    if slate_only:
        installed = InstallServices(host).execute(channel)
    else:
        try:
            InstallAll(
                host, _say, lambda: secrets.token_urlsafe(_PASSWORD_BYTES)
            ).execute(channel)
        except InstallError as error:
            print(error, file=sys.stderr)  # noqa: T201 — вивід команди
            return 1
        installed = channel_from_env(host.read_file(ENV_FILE))
    _say(
        f"Сервіси slate поставлено для каналу {installed}. "
        f"Перевір {ENV_FILE} і запусти: systemctl start slate-api slate-worker"
        + (" slate-telegram" if installed == "telegram" else "")
    )
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="slate")
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('slate')}"
    )
    commands = parser.add_subparsers(dest="command")
    install = commands.add_parser(
        "install",
        help="поставити PostgreSQL, ffmpeg, Jellyfin та інші сервіси, користувача slate, "
        "/etc/slate/slate.env і systemd-юніти slate (потрібен root); готове пропускається",
    )
    install.add_argument(
        "--slate-only",
        action="store_true",
        help="лише користувач slate, slate.env і юніти slate, без зовнішніх сервісів",
    )
    install.add_argument(
        "--channel",
        choices=("notificator", "telegram"),
        help="канал чату; без нього — з наявного slate.env, інакше notificator",
    )
    args = parser.parse_args(argv)
    if args.command == "install":
        sys.exit(_install(args.channel, slate_only=args.slate_only))
    parser.print_help()
