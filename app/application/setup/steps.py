"""Кроки майстра: мережа, теки, фаєрвол."""

import ipaddress
from collections.abc import Sequence

from application.ports.setup import (
    Firewall,
    FirewallRule,
    Folders,
    Network,
    TelegramBots,
    TmdbKeys,
)
from application.setup.wizard import SetupError, Step, StepContext

LAN_IP = "SLATE_LAN_IP"
LAN_CIDR = "SLATE_LAN_CIDR"
JELLYFIN_PORT = "SLATE_JELLYFIN_PORT"
TORRSERVER_PORT = "SLATE_TORRSERVER_PORT"
MEDIA_DIR = "SLATE_MEDIA_DIR"
DOWNLOADS_DIR = "SLATE_DOWNLOADS_DIR"
STRM_DIR = "SLATE_STRM_DIR"
QBIT_GROUP = "SLATE_QBIT_GROUP"

_DEFAULT_JELLYFIN_PORT = "8096"
_DEFAULT_TORRSERVER_PORT = "8090"
_MAX_PORT = 65535
# Теки спільні для slate (власник) і qBittorrent (група): групі запис, нові файли успадковують групу.
_FOLDER_MODE = 0o2775


def _port_problem(value: str) -> str | None:
    if value.isdecimal() and 1 <= int(value) <= _MAX_PORT:
        return None
    return f"Порт — число від 1 до {_MAX_PORT}"


def _path_problem(value: str) -> str | None:
    if not value.startswith("/"):
        return "Шлях має бути абсолютним (починатися з /)"
    if ".." in value.split("/"):
        return "У шляху не може бути «..»"
    return None


def _network_step(network: Network) -> Step:
    def run(ctx: StepContext) -> None:
        addresses = {item.address: item for item in network.lan_addresses()}
        if not addresses:
            raise SetupError(
                "На сервері не знайдено жодної LAN-адреси. Підключи його до мережі й повтори: slate setup network"
            )
        known = ", ".join(addresses)

        def known_address(value: str) -> str | None:
            if value in addresses:
                return None
            return f"Такої адреси на сервері немає. Доступні: {known}"

        ip = ctx.ask(LAN_IP, "LAN IP сервера", next(iter(addresses)), known_address)
        chosen = addresses[ip]
        if chosen.dynamic:
            ctx.say(
                f"⚠️ Адреса {ip} видана за DHCP і може змінитися після перезапуску роутера: "
                "ТВ і Jellyfin перестануть знаходити сервер. "
                "Щоб закріпити її, зроби резервацію за MAC на роутері або задай статичну адресу в налаштуваннях мережі сервера."
            )
        jellyfin = ctx.ask(
            JELLYFIN_PORT, "Порт Jellyfin", _DEFAULT_JELLYFIN_PORT, _port_problem
        )
        torrserver = ctx.ask(
            TORRSERVER_PORT, "Порт TorrServer", _DEFAULT_TORRSERVER_PORT, _port_problem
        )
        cidr = ipaddress.ip_interface(f"{ip}/{chosen.prefix}").network
        ctx.save(
            {
                LAN_IP: ip,
                LAN_CIDR: str(cidr),
                JELLYFIN_PORT: jellyfin,
                TORRSERVER_PORT: torrserver,
            }
        )

    return Step(
        "network",
        "LAN IP сервера і порти",
        (LAN_IP, LAN_CIDR, JELLYFIN_PORT, TORRSERVER_PORT),
        run,
    )


def _folders_step(folders: Folders, service_user: str) -> Step:
    def run(ctx: StepContext) -> None:
        media = ctx.ask(MEDIA_DIR, "Тека медіа (Jellyfin)", "/srv/media", _path_problem)
        downloads = ctx.ask(
            DOWNLOADS_DIR, "Тека скачувань", f"{media}/downloads", _path_problem
        )
        strm = ctx.ask(STRM_DIR, "Тека .strm", f"{media}/strm", _path_problem)
        group = ctx.ask(QBIT_GROUP, "Група qBittorrent", "qbittorrent")
        for path in (media, downloads, strm):
            folders.ensure(path, owner=service_user, group=group, mode=_FOLDER_MODE)
            ctx.say(f"Тека {path}: власник {service_user}, група {group}")
        ctx.save(
            {
                MEDIA_DIR: media,
                DOWNLOADS_DIR: downloads,
                STRM_DIR: strm,
                QBIT_GROUP: group,
            }
        )

    return Step(
        "folders",
        "Теки медіа, скачувань і .strm",
        (MEDIA_DIR, DOWNLOADS_DIR, STRM_DIR, QBIT_GROUP),
        run,
    )


def _firewall_step(firewall: Firewall) -> Step:
    def run(ctx: StepContext) -> None:
        current = ctx.current
        if not all(
            current.get(key) for key in (LAN_CIDR, JELLYFIN_PORT, TORRSERVER_PORT)
        ):
            raise SetupError(
                "Спершу пройди крок мережі, щоб знати локальну мережу й порти: slate setup network"
            )
        rules = [
            FirewallRule(current[LAN_CIDR], int(current[port]))
            for port in (JELLYFIN_PORT, TORRSERVER_PORT)
        ]
        ctx.say(
            "ufw дозволить із локальної мережі "
            + ", ".join(f"{rule.port}/tcp з {rule.source}" for rule in rules)
        )
        if not ctx.confirm("firewall:apply", "Додати правила?", default=True):
            return
        for rule in rules:
            if firewall.has_rule(rule):
                ctx.say(f"Правило {rule.port}/tcp з {rule.source} уже є")
            else:
                firewall.allow(rule)
                ctx.say(f"Додано правило {rule.port}/tcp з {rule.source}")

    # Без ключів: нічого не пишемо у файл, тож крок можна запускати знову (правила не дублюються).
    return Step("firewall", "Фаєрвол ufw для локальної мережі", (), run)


TMDB_API_KEY = "SLATE_TMDB_API_KEY"
TELEGRAM_BOT_TOKEN = "SLATE_TELEGRAM_BOT_TOKEN"  # noqa: S105 — назва змінної, не секрет
TELEGRAM_CHAT_ID = "SLATE_TELEGRAM_CHAT_ID"
CHAT_CHANNEL = "SLATE_CHAT_CHANNEL"
BOOTSTRAP_USERS = "SLATE_BOOTSTRAP_USERS"
TIMEZONE = "SLATE_TIMEZONE"
DOWNLOAD_LIMIT_GB = "SLATE_DOWNLOAD_LIMIT_GB"
TV_DOLBY_VISION = "SLATE_TV_DOLBY_VISION"
TV_MAX_MBPS = "SLATE_TV_MAX_MBPS"
REMUX_DV_CONVERT = "SLATE_REMUX_DV_CONVERT"


def _tmdb_step(tmdb: TmdbKeys) -> Step:
    def run(ctx: StepContext) -> None:
        del ctx

    return Step("tmdb", "Ключ TMDB", (TMDB_API_KEY,), run, secret_keys=(TMDB_API_KEY,))


def _telegram_step(telegram: TelegramBots, group_wait_seconds: float) -> Step:
    def run(ctx: StepContext) -> None:
        del ctx

    return Step(
        "telegram",
        "Бот Telegram і група",
        (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID),
        run,
        secret_keys=(TELEGRAM_BOT_TOKEN,),
    )


def _params_step() -> Step:
    def run(ctx: StepContext) -> None:
        del ctx

    return Step(
        "params",
        "Часова зона, ліміт скачувань, профіль ТВ, ремукс",
        (TIMEZONE, DOWNLOAD_LIMIT_GB, TV_DOLBY_VISION, TV_MAX_MBPS, REMUX_DV_CONVERT),
        run,
    )


def build_steps(  # noqa: PLR0913 — порти кроків і два параметри
    network: Network,
    folders: Folders,
    firewall: Firewall,
    *,
    tmdb: TmdbKeys | None = None,
    telegram: TelegramBots | None = None,
    group_wait_seconds: float = 60.0,
    service_user: str = "slate",
) -> Sequence[Step]:
    steps = [
        _network_step(network),
        _folders_step(folders, service_user),
        _firewall_step(firewall),
    ]
    if tmdb is not None:
        steps.append(_tmdb_step(tmdb))
    if telegram is not None:
        steps.append(_telegram_step(telegram, group_wait_seconds))
    steps.append(_params_step())
    return tuple(steps)
