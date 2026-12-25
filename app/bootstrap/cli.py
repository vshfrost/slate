"""Команда `slate`."""

import argparse
import getpass
import json
import os
import secrets
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from application.doctor.run import Doctor
from application.install.run import InstallAll, InstallError
from application.install.services import (
    ENV_FILE,
    ChannelRemoved,
    ChatChannel,
    InstallServices,
    channel_from_env,
)
from application.prowlarr_access.run import ProwlarrDoor
from application.setup.steps import build_steps
from application.setup.tv import ShowTv
from application.setup.wizard import Setup, SetupError, UnknownStep
from application.update.run import UpdateSlate
from bootstrap.doctor import build_probes
from bootstrap.setup_import import LegacyImporter
from bootstrap.setup_settings import DatabaseSettingsStore
from domain.identity.channel import REMOVED_CHANNEL, REMOVED_CHANNEL_REFUSAL
from infrastructure.setup.checklist import read_checklist
from infrastructure.setup.env_file import EnvFile
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.jellyfin import JellyfinApi
from infrastructure.setup.jellyfin_plugins import JellyfinPluginsApi
from infrastructure.setup.keys import read_answer
from infrastructure.setup.network import IpNetwork
from infrastructure.setup.pin import random_pin
from infrastructure.setup.ports import LocalPorts
from infrastructure.setup.power import LocalPower
from infrastructure.setup.prompts import ConsolePrompter, ScriptedPrompter
from infrastructure.setup.prowlarr import ProwlarrSetup
from infrastructure.setup.qbittorrent import LocalQBittorrentProfile, QBittorrentWebApi
from infrastructure.setup.services import SystemctlLauncher
from infrastructure.setup.system import LocalSystem
from infrastructure.setup.telegram import BotApi
from infrastructure.setup.torrserver import TorrServerWebApi
from infrastructure.system.host import LinuxHost
from infrastructure.system.terminal_loader import loader_for
from infrastructure.update.github import GitHubReleases, open_url
from infrastructure.update.local import LocalReleases
from infrastructure.update.systemd import SystemdServices

DEFAULT_ENV_FILE = "/etc/slate/slate.env"
SLATE_ROOT = "/opt/slate"
RELEASES_REPOSITORY = "vshfrost/slate"
_PASSWORD_BYTES = 24
_WEBHOOK_SECRET_BYTES = 32


def _print(text: str) -> None:
    print(text)  # noqa: T201 — вивід команди


def _say(text: str) -> None:
    print(text, flush=True)  # noqa: T201 — вивід команди


def _install(channel: ChatChannel | None, *, slate_only: bool) -> int:
    host = LinuxHost()
    try:
        if slate_only:
            services = InstallServices(host)
            installed = services.execute(channel)
            if (advice := services.restart_advice()) is not None:
                _say(advice)
        else:
            InstallAll(
                host,
                _say,
                lambda: secrets.token_urlsafe(_PASSWORD_BYTES),
                loader=loader_for(sys.stdout, os.environ.get("TERM")),
            ).execute(channel)
            installed = channel_from_env(host.read_file(ENV_FILE))
    except (InstallError, ChannelRemoved) as error:
        print(error, file=sys.stderr)  # noqa: T201 — вивід команди
        return 1
    _say(
        f"Сервіси slate поставлено ({_channel_note(installed)}). "
        f"Перевір {ENV_FILE} і запусти: systemctl start slate-api slate-worker"
        + (" slate-telegram" if installed == "telegram" else "")
    )
    return 0


def _chat_channel(name: str) -> str:
    if name == REMOVED_CHANNEL:
        raise argparse.ArgumentTypeError(REMOVED_CHANNEL_REFUSAL)
    return name


def _channel_note(channel: ChatChannel | None) -> str:
    if channel is None:
        return "без зовнішнього каналу, лише борда; Telegram підключає slate setup telegram"
    return f"канал {channel}"


def _update(requested: str | None) -> int:
    store = LocalReleases(Path(SLATE_ROOT))
    with tempfile.TemporaryDirectory(prefix="slate-update-") as workdir:
        feed = GitHubReleases(RELEASES_REPOSITORY, open_url, workdir)
        result = UpdateSlate(feed, store, SystemdServices()).execute(requested)
    ok = result.status in ("updated", "up_to_date")
    print(result.text, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


def _setup(step: str | None, answers_file: str | None, env_file: str) -> int:
    prompter: ConsolePrompter | ScriptedPrompter
    if answers_file:
        answers = json.loads(Path(answers_file).read_text())
        prompter = ScriptedPrompter(answers, _print)
    else:
        prompter = ConsolePrompter(
            read=input,
            read_secret=getpass.getpass,
            write=_print,
            read_yes_no=read_answer,
            read_checklist=read_checklist,
        )
    settings = EnvFile(Path(env_file))
    wizard = Setup(
        build_steps(
            IpNetwork(),
            LocalFolders(),
            UfwFirewall(),
            qbittorrent=(QBittorrentWebApi(), LocalQBittorrentProfile()),
            torrserver=TorrServerWebApi(),
            telegram=BotApi(),
            prowlarr=ProwlarrSetup(),
            jellyfin=JellyfinApi(),
            jellyfin_webhook=JellyfinPluginsApi(),
            new_secret=lambda: secrets.token_urlsafe(_WEBHOOK_SECRET_BYTES),
            new_password=lambda: secrets.token_urlsafe(_PASSWORD_BYTES),
            new_pin=random_pin,
            launcher=SystemctlLauncher(),
            power=LocalPower(),
            system=LocalSystem(),
            legacy=LegacyImporter(settings.read),
            ports=LocalPorts(),
        ),
        prompter,
        settings,
        # Часова зона, ліміт скачувань, профіль ТВ і перетворення Dolby Vision живуть у базі.
        DatabaseSettingsStore(settings.read),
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


def _prowlarr(*, close: bool, env_file: str) -> int:
    door = ProwlarrDoor(
        EnvFile(Path(env_file)),
        ProwlarrSetup(),
        UfwFirewall(),
        is_root=lambda: os.geteuid() == 0,
    )
    result = door.close() if close else door.open()
    print(result.text, file=sys.stdout if result.ok else sys.stderr)
    return 0 if result.ok else 1


def _tv(env_file: str) -> int:
    try:
        ShowTv(
            EnvFile(Path(env_file)),
            IpNetwork(),
            JellyfinApi(),
            ConsolePrompter(
                read=input,
                read_secret=getpass.getpass,
                write=_print,
                read_yes_no=read_answer,
            ),
            random_pin,
        ).execute()
    except SetupError as error:
        print(f"Помилка: {error}", file=sys.stderr)  # noqa: T201 — вивід команди
        return 1
    return 0


def _doctor(env_file: str) -> int:
    report = Doctor(build_probes(env_file)).run()
    # Без перевірок (не root, нема slate.env) — це помилка запуску, вона йде в stderr.
    print(report.render(), file=sys.stderr if report.fatal else sys.stdout)
    return report.exit_code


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
        type=_chat_channel,
        choices=("telegram",),
        help="зовнішній канал чату; без нього — з наявного slate.env, інакше каналу нема (лише борда)",
    )
    update = commands.add_parser(
        "update",
        help="оновити slate до останнього релізу або вказаної версії (потрібен root)",
    )
    update.add_argument(
        "--version",
        dest="target",
        metavar="ВЕРСІЯ",
        help="поставити цю версію, наприклад 0.2.0 чи 0.3.0rc1 (типово — остання)",
    )
    setup = commands.add_parser(
        "setup",
        help="майстер налаштування: мережа, теки, фаєрвол, qBittorrent, TorrServer, Telegram, Prowlarr, Jellyfin, параметри, кришка ноутбука, імпорт зі старого агента, запуск служб",
    )
    setup.add_argument("step", nargs="?", help="пройти лише цей крок")
    setup.add_argument(
        "--answers",
        metavar="ФАЙЛ",
        help="JSON з відповідями за ключами питань (без розмови з людиною, для тестів)",
    )
    setup.add_argument("--env-file", default=DEFAULT_ENV_FILE, help=argparse.SUPPRESS)
    prowlarr = commands.add_parser(
        "prowlarr",
        help="відкрити Prowlarr для домашньої мережі й показати адресу, логін і пароль; --close закриває доступ (потрібен root)",
    )
    prowlarr.add_argument(
        "--close", action="store_true", help="знову закрити Prowlarr для мережі"
    )
    prowlarr.add_argument(
        "--env-file", default=DEFAULT_ENV_FILE, help=argparse.SUPPRESS
    )
    tv = commands.add_parser(
        "tv",
        help="показати, що ввести на телевізорі (адреса, логін), і за згодою створити новий пароль користувача tv (потрібен root)",
    )
    tv.add_argument("--env-file", default=DEFAULT_ENV_FILE, help=argparse.SUPPRESS)
    doctor = commands.add_parser(
        "doctor",
        help="перевірити встановлений slate, його сервіси й зв'язки між ними (потрібен root); нічого не змінює",
    )
    doctor.add_argument("--env-file", default=DEFAULT_ENV_FILE, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.command == "install":
        sys.exit(_install(args.channel, slate_only=args.slate_only))
    if args.command == "update":
        raise SystemExit(_update(args.target))
    if args.command == "setup":
        raise SystemExit(_setup(args.step, args.answers, args.env_file))
    if args.command == "prowlarr":
        raise SystemExit(_prowlarr(close=args.close, env_file=args.env_file))
    if args.command == "tv":
        raise SystemExit(_tv(args.env_file))
    if args.command == "doctor":
        raise SystemExit(_doctor(args.env_file))
    parser.print_help()
