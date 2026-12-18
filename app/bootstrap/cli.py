"""Команда `slate`."""

import argparse
import getpass
import json
import sys
from importlib.metadata import version
from pathlib import Path

from application.install.services import ChatChannel, InstallServices
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError, UnknownStep
from infrastructure.setup.env_file import EnvFile
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.network import IpNetwork
from infrastructure.setup.prompts import ConsolePrompter, ScriptedPrompter
from infrastructure.setup.telegram import BotApi
from infrastructure.setup.tmdb import TmdbKeyCheck
from infrastructure.system.host import LinuxHost

DEFAULT_ENV_FILE = "/etc/slate/slate.env"


def _print(text: str) -> None:
    print(text)  # noqa: T201 — вивід команди


def _install(channel: ChatChannel | None) -> None:
    installed = InstallServices(LinuxHost()).execute(channel)
    print(  # noqa: T201 — вивід команди
        f"Сервіси slate поставлено для каналу {installed}. "
        "Заповни /etc/slate/slate.env і запусти: systemctl start slate-api slate-worker"
        + (" slate-telegram" if installed == "telegram" else "")
    )


def _setup(step: str | None, answers_file: str | None, env_file: str) -> int:
    prompter: ConsolePrompter | ScriptedPrompter
    if answers_file:
        answers = json.loads(Path(answers_file).read_text())
        prompter = ScriptedPrompter(answers, _print)
    else:
        prompter = ConsolePrompter(
            read=input, read_secret=getpass.getpass, write=_print
        )
    wizard = Setup(
        build_steps(
            IpNetwork(),
            LocalFolders(),
            UfwFirewall(),
            tmdb=TmdbKeyCheck(),
            telegram=BotApi(),
        ),
        prompter,
        EnvFile(Path(env_file)),
    )
    try:
        wizard.run(step)
    except UnknownStep as error:
        print(error, file=sys.stderr)  # noqa: T201 — вивід команди
        return 2
    except SetupError as error:
        print(f"Помилка: {error}", file=sys.stderr)  # noqa: T201 — вивід команди
        return 1
    return 0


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
    setup = commands.add_parser(
        "setup",
        help="майстер налаштування: мережа, теки, фаєрвол, TMDB, Telegram, параметри",
    )
    setup.add_argument("step", nargs="?", help="пройти лише цей крок")
    setup.add_argument(
        "--answers",
        metavar="ФАЙЛ",
        help="JSON з відповідями за ключами питань (без розмови з людиною, для тестів)",
    )
    setup.add_argument("--env-file", default=DEFAULT_ENV_FILE, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.command == "install":
        _install(args.channel)
        return
    if args.command == "setup":
        raise SystemExit(_setup(args.step, args.answers, args.env_file))
    parser.print_help()
