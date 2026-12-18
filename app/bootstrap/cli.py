"""Команда `slate`."""

import argparse
from importlib.metadata import version

from application.install.services import ChatChannel, InstallServices
from infrastructure.system.host import LinuxHost


def _install(channel: ChatChannel | None) -> None:
    installed = InstallServices(LinuxHost()).execute(channel)
    print(  # noqa: T201 — вивід команди
        f"Сервіси slate поставлено для каналу {installed}. "
        "Заповни /etc/slate/slate.env і запусти: systemctl start slate-api slate-worker"
        + (" slate-telegram" if installed == "telegram" else "")
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="slate")
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('slate')}"
    )
    commands = parser.add_subparsers(dest="command")
    install = commands.add_parser(
        "install",
        help="створити користувача slate, /etc/slate/slate.env і systemd-сервіси (потрібен root)",
    )
    install.add_argument(
        "--channel",
        choices=("notificator", "telegram"),
        help="канал чату; без нього — з наявного slate.env, інакше notificator",
    )
    args = parser.parse_args(argv)
    if args.command == "install":
        _install(args.channel)
        return
    parser.print_help()
