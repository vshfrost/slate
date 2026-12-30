"""Кроки майстра: мережа, теки, фаєрвол, Telegram, Prowlarr, параметри."""

import ipaddress
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from application.chat.commands import FIND_BUTTON, NOW_BUTTON
from application.install.qbittorrent_port import PORT_KEY as QBIT_PORT
from application.install.service_units import QBITTORRENT_PORT
from application.install.services import API, ENV_FILE, MIGRATE, TELEGRAM, WORKER
from application.ports.setup import (
    BotInfo,
    ChatPerson,
    Firewall,
    FirewallRule,
    Folders,
    JellyfinPlugins,
    JellyfinServers,
    LegacyImport,
    LibrarySpec,
    LidPower,
    Network,
    PortProbe,
    ProwlarrAccess,
    ProwlarrServer,
    QBittorrentApi,
    QBittorrentProfile,
    ServiceLauncher,
    ServiceUnavailable,
    SystemInfo,
    TelegramBots,
    TorrServerApi,
)
from application.setup import qbittorrent_conf, webhook
from application.setup.trackers import add_account_trackers, choose_trackers
from application.setup.tv_access import TV_USER, ensure_tv, setup_block
from application.setup.wizard import SetupError, Step, StepContext, Validator

LAN_IP = "SLATE_LAN_IP"
LAN_CIDR = "SLATE_LAN_CIDR"
JELLYFIN_PORT = "SLATE_JELLYFIN_PORT"
TORRSERVER_PORT = "SLATE_TORRSERVER_PORT"
STREAM_BASE_URL = "SLATE_STREAM_BASE_URL"
MEDIA_DIR = "SLATE_MEDIA_DIR"
DOWNLOADS_DIR = "SLATE_DOWNLOADS_DIR"
STRM_DIR = "SLATE_STRM_DIR"
QBIT_GROUP = "SLATE_QBIT_GROUP"

DEFAULT_JELLYFIN_PORT = "8096"
_DEFAULT_TORRSERVER_PORT = "8090"
_MAX_PORT = 65535
JELLYFIN_DISCOVERY_PORT = 7359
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


_NO_NETWORK = (
    "Сервер не підключений до мережі: нема типового маршруту й LAN-адреси. "
    "Для налаштування підключи сервер до мережі й повтори: slate setup network"
)


def _network_step(network: Network) -> Step:
    def run(ctx: StepContext) -> None:
        addresses = {item.address: item for item in network.lan_addresses()}
        primary = network.default_route_address()
        if not addresses or (ctx.guided and primary is None):
            raise SetupError(_NO_NETWORK)
        # Типова адреса — інтерфейс типового маршруту (не Docker і не VPN); без маршруту — перша.
        detected = primary or next(iter(addresses.values()))
        known = ", ".join(addresses)

        def known_address(value: str) -> str | None:
            if value in addresses:
                return None
            return f"Такої адреси на сервері немає. Доступні: {known}"

        ip = ctx.decide(LAN_IP, "LAN IP сервера", detected.address, known_address)
        # Збережена адреса зникла з сервера: беремо нинішню.
        chosen = addresses.get(ip) or detected
        ip = chosen.address
        if chosen.dynamic:
            ctx.say(
                f"⚠️ Адресу сервера {ip} видає роутер, і вона може змінитися. "
                "Закріпи її в роутері (резервація адреси за MAC) — тоді ТВ завжди знайде сервер. "
                "Налаштування я продовжую; якщо адреса зміниться, slate сам оновить адресу стрімів."
            )
        jellyfin = ctx.decide(
            JELLYFIN_PORT, "Порт Jellyfin", DEFAULT_JELLYFIN_PORT, _port_problem
        )
        torrserver = ctx.decide(
            TORRSERVER_PORT, "Порт TorrServer", _DEFAULT_TORRSERVER_PORT, _port_problem
        )
        cidr = ipaddress.ip_interface(f"{ip}/{chosen.prefix}").network
        values = {
            LAN_IP: ip,
            LAN_CIDR: str(cidr),
            JELLYFIN_PORT: jellyfin,
            TORRSERVER_PORT: torrserver,
        }
        # Свою адресу стрімів (задану вручну чи з ім'ям хоста) не чіпаємо.
        base = ctx.current.get(STREAM_BASE_URL)
        old_ip = ctx.current.get(LAN_IP)
        if not base or (old_ip and replace_url_host(base, old_ip, ip)):
            values[STREAM_BASE_URL] = f"http://{ip}:{torrserver}"
        ctx.save(values)

    return Step(
        "network",
        "LAN IP сервера і порти",
        (LAN_IP, LAN_CIDR, JELLYFIN_PORT, TORRSERVER_PORT, STREAM_BASE_URL),
        run,
    )


def replace_url_host(url: str, old: str, new: str) -> str | None:
    """Та сама адреса з новим IP; None — хост адреси не `old` (ім'я хоста чи інший IP)."""
    moved, count = re.subn(
        rf"^(https?://){re.escape(old)}(?=[:/?#]|$)", rf"\g<1>{new}", url
    )
    return moved if count else None


def _folders_step(folders: Folders, service_user: str) -> Step:
    def run(ctx: StepContext) -> None:
        media = ctx.decide(
            MEDIA_DIR, "Тека медіа (Jellyfin)", "/srv/media", _path_problem
        )
        downloads = ctx.decide(
            DOWNLOADS_DIR, "Тека скачувань", f"{media}/downloads", _path_problem
        )
        strm = ctx.decide(STRM_DIR, "Тека .strm", f"{media}/strm", _path_problem)
        group = ctx.decide(QBIT_GROUP, "Група qBittorrent", "qbittorrent")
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
        # Автопошук Jellyfin: застосунок на ТВ сам знаходить сервер у локальній мережі.
        rules.append(FirewallRule(current[LAN_CIDR], JELLYFIN_DISCOVERY_PORT, "udp"))
        ctx.say(
            "ufw дозволить із локальної мережі "
            + ", ".join(f"{rule.port}/{rule.proto} з {rule.source}" for rule in rules)
        )
        if not ctx.agree("firewall:apply", "Додати правила?", automatic=True):
            return
        for rule in rules:
            label = f"{rule.port}/{rule.proto} з {rule.source}"
            if firewall.has_rule(rule):
                ctx.say(f"Правило {label} уже є")
            else:
                firewall.allow(rule)
                ctx.say(f"Додано правило {label}")

    # Без ключів: нічого не пишемо у файл, тож крок можна запускати знову (правила не дублюються).
    return Step("firewall", "Фаєрвол ufw для локальної мережі", (), run)


API_HOST = "SLATE_API_HOST"
API_PORT = "SLATE_API_PORT"
_DEFAULT_API_PORT = "8000"
# API слухає всі адреси сервера: адреса може змінитися, а пускає лише ufw (локальна мережа) і перевірка Host.
_API_OPEN_HOST = "0.0.0.0"  # noqa: S104


def _api_step(
    firewall: Firewall, ports: PortProbe, launcher: ServiceLauncher | None
) -> Step:
    def run(ctx: StepContext) -> None:
        current = ctx.current
        if not (current.get(LAN_IP) and current.get(LAN_CIDR)):
            raise SetupError(
                "Спершу пройди крок мережі, щоб знати локальну мережу: slate setup network"
            )
        port_text = ctx.decide(
            API_PORT, "Порт API slate", _DEFAULT_API_PORT, _port_problem
        )
        port = int(port_text)
        # Порт, на якому вже працює сам slate, зайнятим не вважається.
        ours = port_text == (current.get(API_PORT) or _DEFAULT_API_PORT) and (
            API_PORT in current or (launcher is not None and launcher.is_active(API))
        )
        if not ours and ports.is_busy(port):
            ctx.say(
                f"Порт {port} зайнятий іншою програмою, тому API slate для локальної мережі я не відкриваю; "
                f"наявні налаштування й правила не змінено. Вибери вільний порт: slate setup api "
                f"(питання {API_PORT}), або звільни {port}."
            )
            return
        ctx.save({API_HOST: _API_OPEN_HOST, API_PORT: port_text})
        rule = FirewallRule(current[LAN_CIDR], port)
        if firewall.has_rule(rule):
            ctx.say(f"Правило ufw {port}/tcp з {rule.source} уже є")
        else:
            firewall.allow(rule)
            ctx.say(f"Додано правило ufw {port}/tcp з {rule.source}")
        ctx.say(
            f"API slate відкрито в локальній мережі: http://{current[LAN_IP]}:{port}/ "
            "(без входу; ufw пускає лише домашню мережу)."
        )

    return Step("api", "API slate у локальній мережі", (API_HOST, API_PORT), run)


QBIT_URL = "SLATE_QBIT_URL"
QBIT_USER = "SLATE_QBIT_USER"
QBIT_PASSWORD = "SLATE_QBIT_PASSWORD"  # noqa: S105 — назва змінної, не секрет
QBIT_SAVE_PATH = "SLATE_QBIT_SAVE_PATH"
TORRSERVER_URL = "SLATE_TORRSERVER_URL"
TORRSERVER_CACHE_MB = "SLATE_TORRSERVER_CACHE_MB"
TELEGRAM_BOT_TOKEN = "SLATE_TELEGRAM_BOT_TOKEN"  # noqa: S105 — назва змінної, не секрет
TELEGRAM_CHAT_ID = "SLATE_TELEGRAM_CHAT_ID"
CHAT_CHANNEL = "SLATE_CHAT_CHANNEL"
BOOTSTRAP_USERS = "SLATE_BOOTSTRAP_USERS"
TIMEZONE = "SLATE_TIMEZONE"
DOWNLOAD_LIMIT_GB = "SLATE_DOWNLOAD_LIMIT_GB"
TV_DOLBY_VISION = "SLATE_TV_DOLBY_VISION"
TV_MAX_MBPS = "SLATE_TV_MAX_MBPS"
REMUX_DV_CONVERT = "SLATE_REMUX_DV_CONVERT"
PROWLARR_URL = "SLATE_PROWLARR_URL"
PROWLARR_API_KEY = "SLATE_PROWLARR_API_KEY"
PROWLARR_USER = "SLATE_PROWLARR_USER"
PROWLARR_PASSWORD = "SLATE_PROWLARR_PASSWORD"  # noqa: S105 — назва змінної, не секрет
_PROWLARR_LOGIN = "slate"
_PROWLARR_PORT = 9696
_DEFAULT_PROWLARR_URL = "http://127.0.0.1:9696"
_FLARESOLVERR_URL = "http://127.0.0.1:8191"


_GROUP_ATTEMPTS = 3
_NOT_A_COMMAND = "Це не команда: групу я впізнаю лише за нею. Надішли в групу {command}"
_SILENCE_HINT = (
    "Команда не дійшла. Перевір: бот доданий у групу; ти пишеш саме в групу, а не боту в особисті; "
    "команда — {command}; у бота нема webhook."
)
_BUTTON_TEXT = (
    f"Бот налаштований. Щоб шукати, натисни «{FIND_BUTTON}» під полем вводу, "
    f"а щоб побачити, що є, — «{NOW_BUTTON}»."
)


def _positive_int(message: str) -> Validator:
    def check(value: str) -> str | None:
        return None if value.isdecimal() and int(value) > 0 else message

    return check


def _timezone_problem(value: str) -> str | None:
    try:
        ZoneInfo(value)
    except ZoneInfoNotFoundError, ValueError, OSError:
        return "Невідома часова зона. Назва IANA, наприклад Europe/Kyiv"
    return None


def _flag(value: str | None, *, default: bool) -> bool:
    return default if value is None else value == "true"


def _with_admin(users: str, author: str) -> str:
    """`id:роль,…` з автором у ролі admin: наявний запис оновлюється, інші лишаються."""
    entries = [item.strip() for item in users.split(",") if item.strip()]
    admin = f"{author}:admin"
    for index, item in enumerate(entries):
        if item.partition(":")[0] == author:
            entries[index] = admin
            break
    else:
        entries.append(admin)
    return ",".join(entries)


_MIN_QBIT_PASSWORD = 6  # менше qBittorrent не приймає
_MIB = 1024 * 1024
_DEFAULT_CACHE_MB = "256"
_DEFAULT_DOWNLOADS = "/srv/media/downloads"


def _until_up[T](ctx: StepContext, step: str, action: Callable[[], T]) -> T:
    """Виконує `action`, доки сервіс не відповість; після кожної невдачі питає, чи повторити."""
    while True:
        try:
            return action()
        except ServiceUnavailable as error:
            ctx.say(f"⚠️ {error}")
            if not ctx.confirm(f"retry:{step}", "Спробувати ще раз?", default=True):
                raise SetupError(
                    f"{error}. Усуни причину й повтори: slate setup {step}"
                ) from error


def _qbit_password_problem(value: str) -> str | None:
    if len(value) >= _MIN_QBIT_PASSWORD:
        return None
    return f"Пароль — щонайменше {_MIN_QBIT_PASSWORD} символів"


def _no_password_generator() -> str:
    raise ValueError(
        "Кроки qbittorrent і prowlarr потребують генератора пароля (new_password)"
    )


def _url_problem(value: str) -> str | None:
    if value.startswith(("http://", "https://")):
        return None
    return "Адреса починається з http:// або https://"


QBIT_PROXY_PORT = "SLATE_QBIT_PROXY_PORT"
_DEFAULT_QBIT_PROXY_PORT = "8093"


def _open_qbittorrent_proxy(ctx: StepContext, firewall: Firewall) -> None:
    """qBittorrent з кабінету (docs/qbittorrent-board.md): окремий порт проксі для домашньої мережі.

    Власний порт qBittorrent слухає лише 127.0.0.1 і в ufw не відкривається ніколи.
    Доступ на порту проксі дає лише кнопка в кабінеті, а ufw пускає лише домашню мережу.
    """
    cidr = ctx.current.get(LAN_CIDR)
    if not cidr:
        ctx.say(
            "Проксі: порт проксі qBittorrent не відкрито: не знаю домашньої мережі (SLATE_LAN_CIDR)."
        )
        return
    port = ctx.current.get(QBIT_PROXY_PORT) or _DEFAULT_QBIT_PROXY_PORT
    ctx.save({QBIT_PROXY_PORT: port})
    rule = FirewallRule(cidr, int(port))
    if not firewall.has_rule(rule):
        firewall.allow(rule)
    ctx.say(
        f"qBittorrent відкривається з кабінету slate на порту {port}/tcp (лише для {cidr}; доступ дає кнопка в кабінеті)."
    )


def _qbittorrent_step(
    api: QBittorrentApi,
    profile: QBittorrentProfile,
    firewall: Firewall,
    new_password: Callable[[], str],
) -> Step:
    def run(ctx: StepContext) -> None:
        user = ctx.decide(QBIT_USER, "Логін веб-інтерфейсу qBittorrent", "admin")
        password = ctx.secret_or_generate(
            QBIT_PASSWORD,
            "Пароль веб-інтерфейсу qBittorrent",
            new_password,
            _qbit_password_problem,
        )
        save_path = ctx.decide(
            QBIT_SAVE_PATH,
            "Тека збереження qBittorrent",
            ctx.current.get(DOWNLOADS_DIR) or _DEFAULT_DOWNLOADS,
            _path_problem,
        )
        # Порт той самий, що в юніті qBittorrent (--webui-port), щоб конфіг і запуск не розходилися.
        port = int(ctx.current.get(QBIT_PORT) or QBITTORRENT_PORT)
        url = f"http://127.0.0.1:{port}"
        existing = profile.read_conf()
        conf = qbittorrent_conf.merge(
            existing,
            port=port,
            user=user,
            password=password,
            save_path=save_path,
            salt=profile.new_salt(),
        )
        if conf != existing:
            # Працюючий qBittorrent перезаписує конфіг при виході: спершу зупинка, потім запис і старт.
            if profile.is_running():
                profile.stop()
            profile.write_conf(conf)
            profile.start()
        elif not profile.is_running():
            profile.start()
        count = _until_up(ctx, "qbittorrent", lambda: api.torrents(url, user, password))
        ctx.say(f"qBittorrent відповідає на {url}: торентів {count}")
        ctx.save(
            {
                QBIT_URL: url,
                QBIT_USER: user,
                QBIT_PASSWORD: password,
                QBIT_SAVE_PATH: save_path,
            }
        )
        _open_qbittorrent_proxy(ctx, firewall)

    return Step(
        "qbittorrent",
        "qBittorrent: логін, пароль, тека збереження",
        (QBIT_URL, QBIT_USER, QBIT_PASSWORD, QBIT_SAVE_PATH),
        run,
        secret_keys=(QBIT_PASSWORD,),
    )


def _torrserver_step(api: TorrServerApi) -> Step:
    def run(ctx: StepContext) -> None:
        port = ctx.current.get(TORRSERVER_PORT) or _DEFAULT_TORRSERVER_PORT
        url = ctx.decide(
            TORRSERVER_URL,
            "Адреса TorrServer",
            f"http://127.0.0.1:{port}",
            _url_problem,
        ).rstrip("/")
        cache_mb = int(
            ctx.decide(
                TORRSERVER_CACHE_MB,
                "Кеш TorrServer, МБ",
                _DEFAULT_CACHE_MB,
                _positive_int("Розмір кешу — ціле число мегабайт більше нуля"),
            )
        )

        def configure() -> int:
            # TorrServer замінює налаштування цілком: беремо наявні й міняємо лише кеш.
            wanted = cache_mb * _MIB
            api.apply(url, {**api.settings(url), "CacheSize": wanted})
            if api.settings(url).get("CacheSize") != wanted:
                raise ServiceUnavailable("TorrServer не зберіг налаштування кешу")
            return api.torrents(url)

        count = _until_up(ctx, "torrserver", configure)
        ctx.say(f"TorrServer відповідає на {url}: торентів {count}")
        ctx.save({TORRSERVER_URL: url, TORRSERVER_CACHE_MB: str(cache_mb)})

    return Step(
        "torrserver",
        "TorrServer: адреса й кеш",
        (TORRSERVER_URL, TORRSERVER_CACHE_MB),
        run,
    )


@contextmanager
def _sole_reader(ctx: StepContext, launcher: ServiceLauncher | None) -> Iterator[None]:
    """Оновлення бота читає хтось один: працюючу службу на час пошуку групи зупиняє майстер."""
    if launcher is None or not launcher.is_active(TELEGRAM):
        yield
        return
    launcher.stop(TELEGRAM)
    ctx.say(f"{TELEGRAM} зупинена, поки шукаю групу.")
    try:
        yield
    finally:
        problem = launcher.restart(TELEGRAM)
        ctx.say(
            f"{TELEGRAM} запущена знову."
            if problem is None
            else f"{TELEGRAM} не запустилася ({problem}). Причина: journalctl -u {TELEGRAM} -n 50"
        )


def _telegram_step(
    telegram: TelegramBots,
    group_wait_seconds: float,
    launcher: ServiceLauncher | None,
) -> Step:
    def run(ctx: StepContext) -> None:
        # Загальний прохід Telegram не нав'язує: без нього slate працює з бордою. `slate setup telegram` не питає.
        if ctx.guided and not ctx.confirm(
            "telegram:connect", "Підключити Telegram?", default=False
        ):
            ctx.say("Telegram не підключаю. Підключити пізніше: slate setup telegram")
            return
        found: list[BotInfo] = []

        def check(token: str) -> str | None:
            info = telegram.get_me(token) if token else None
            if info is None:
                return "Токен не підійшов: Telegram його не знає. Скопіюй токен від @BotFather повністю"
            found[:] = [info]
            return None

        token = ctx.secret(TELEGRAM_BOT_TOKEN, "Токен бота (від @BotFather)", check)
        ctx.save({TELEGRAM_BOT_TOKEN: token})
        bot = found[0]
        ctx.say(f"Бот @{bot.username} знайдено.")
        # З іменем бота команда доходить і з увімкненим Group Privacy. `/version` нічого не починає,
        # якщо служба згодом прочитає її ще раз.
        command = f"/version@{bot.username}"
        with _sole_reader(ctx, launcher):
            ctx.say(
                f"Додай бота в групу й надішли там команду {command} — "
                "я запам'ятаю групу, а автора зроблю admin."
            )
            for _ in range(_GROUP_ATTEMPTS):
                message = telegram.wait_for_group_command(
                    token,
                    group_wait_seconds,
                    lambda: ctx.say(_NOT_A_COMMAND.format(command=command)),
                )
                if message is not None:
                    break
                ctx.say(_SILENCE_HINT.format(command=command))
            else:
                raise SetupError(
                    "Команда з групи не прийшла. Перевір пункти вище й повтори: slate setup telegram"
                )
            ctx.save(
                {
                    CHAT_CHANNEL: "telegram",
                    TELEGRAM_CHAT_ID: message.chat_id,
                    BOOTSTRAP_USERS: _with_admin(
                        ctx.current.get(BOOTSTRAP_USERS, ""), message.author_id
                    ),
                }
            )
        ctx.say(
            f"Група {message.chat_id} записана, {message.author_name} (id {message.author_id}) — admin."
        )
        try:
            telegram.show_button(token, message.chat_id, _BUTTON_TEXT)
        except SetupError as error:
            ctx.say(
                f"⚠️ Кнопку «{FIND_BUTTON}» показати не вдалося: {error}. "
                "Вона з'явиться з першою відповіддю бота."
            )
        if not ctx.guided:
            ctx.say(
                "Щоб усі служби взяли нові налаштування, виконай: slate setup launch"
            )

    return Step(
        "telegram",
        "Бот Telegram і група",
        (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID),
        run,
        secret_keys=(TELEGRAM_BOT_TOKEN,),
    )


PROWLARR_PROXY_PORT = "SLATE_PROWLARR_PROXY_PORT"
_DEFAULT_PROXY_PORT = "8092"


def _open_board_proxy(ctx: StepContext, firewall: Firewall) -> None:
    """Prowlarr з кабінету (docs/prowlarr-board.md): окремий порт проксі для домашньої мережі. Порт 9696 це не чіпає.

    Проксі входить у Prowlarr логіном slate, тож без нього (вхід задав сам користувач) порт не відкривається.
    Доступ на порту дає лише кнопка в кабінеті, а ufw пускає лише домашню мережу.
    """
    cidr = ctx.current.get(LAN_CIDR)
    if not ctx.current.get(PROWLARR_PASSWORD):
        ctx.say(
            "Проксі: порт проксі Prowlarr не відкрито: slate не знає пароля Prowlarr."
        )
        return
    if not cidr:
        ctx.say(
            "Проксі: порт проксі Prowlarr не відкрито: не знаю домашньої мережі (SLATE_LAN_CIDR)."
        )
        return
    port = ctx.current.get(PROWLARR_PROXY_PORT) or _DEFAULT_PROXY_PORT
    ctx.save({PROWLARR_PROXY_PORT: port})
    rule = FirewallRule(cidr, int(port))
    if not firewall.has_rule(rule):
        firewall.allow(rule)
    ctx.say(
        f"Prowlarr відкривається з кабінету slate на порту {port}/tcp (лише для {cidr}; доступ дає кнопка в кабінеті)."
    )


def _protect_prowlarr(
    ctx: StepContext,
    prowlarr: ProwlarrAccess,
    server: ProwlarrServer,
    firewall: Firewall,
    new_password: Callable[[], str],
) -> None:
    """Вхід за паролем і прослуховування лише 127.0.0.1; відкритий через `slate prowlarr` доступ лишається."""
    if not ctx.current.get(PROWLARR_PASSWORD):
        password = new_password()
        if server.set_login(_PROWLARR_LOGIN, password):
            ctx.save({PROWLARR_USER: _PROWLARR_LOGIN, PROWLARR_PASSWORD: password})
            ctx.say("Вхід у Prowlarr захищено паролем; його покаже slate prowlarr.")
        else:
            ctx.say("Логін і пароль Prowlarr уже задано вами: slate їх не змінює.")
    cidr = ctx.current.get(LAN_CIDR)
    _open_board_proxy(ctx, firewall)
    if cidr and firewall.has_rule(FirewallRule(cidr, _PROWLARR_PORT)):
        ctx.say(
            "Prowlarr відкрито для домашньої мережі: slate prowlarr --close закриє."
        )
    elif prowlarr.set_bind_address("127.0.0.1"):
        if not prowlarr.restart():
            raise SetupError(
                "Prowlarr не запустився після зміни адреси. Причина в журналі: journalctl -u prowlarr -n 50"
            )
        ctx.say("Prowlarr закрито для мережі: він приймає з'єднання лише з сервера.")


def _prowlarr_step(
    prowlarr: ProwlarrAccess, firewall: Firewall, new_password: Callable[[], str]
) -> Step:
    def run(ctx: StepContext) -> None:
        url = ctx.current.get(PROWLARR_URL) or _DEFAULT_PROWLARR_URL
        api_key = prowlarr.read_api_key()
        server = prowlarr.connect(url, api_key)
        tag = server.ensure_flaresolverr(_FLARESOLVERR_URL)
        ctx.save({PROWLARR_URL: url, PROWLARR_API_KEY: api_key})
        ctx.say(
            f"Ключ Prowlarr взято з config.xml. FlareSolverr ({_FLARESOLVERR_URL}) підключено як проксі з тегом flaresolverr."
        )
        choose_trackers(ctx, server, tag)
        add_account_trackers(ctx, server, tag)
        _protect_prowlarr(ctx, prowlarr, server, firewall, new_password)

    return Step(
        "prowlarr",
        "Prowlarr, FlareSolverr, індексатори",
        (PROWLARR_URL, PROWLARR_API_KEY),
        run,
        secret_keys=(PROWLARR_API_KEY,),
    )


_DEFAULT_LIMIT_GB = 70
_LIMIT_SHARE_PERCENT = 80
_DEFAULT_TIMEZONE = "Europe/Kyiv"


def _system_timezone(system: SystemInfo | None) -> str:
    found = system.timezone() if system else None
    return found if found and _timezone_problem(found) is None else _DEFAULT_TIMEZONE


def _limit_default(ctx: StepContext, system: SystemInfo | None) -> str:
    """70 ГБ; вільного місця менше → 80% вільного (майстер каже, скільки вийшло)."""
    if system is None or ctx.current.get(DOWNLOAD_LIMIT_GB):
        return str(_DEFAULT_LIMIT_GB)
    path = ctx.current.get(DOWNLOADS_DIR) or _DEFAULT_DOWNLOADS
    free = system.free_gb(path)
    if free >= _DEFAULT_LIMIT_GB:
        return str(_DEFAULT_LIMIT_GB)
    limit = max(1, int(free * _LIMIT_SHARE_PERCENT // 100))
    ctx.say(
        f"Вільного місця на диску з {path} лише {int(free)} ГБ, тому ліміт скачувань — {limit} ГБ "
        f"({_LIMIT_SHARE_PERCENT}% вільного). Змінити: slate setup params"
    )
    return str(limit)


def _params_step(system: SystemInfo | None = None) -> Step:
    def run(ctx: StepContext) -> None:
        current = ctx.current
        timezone = ctx.decide(
            TIMEZONE,
            "Часова зона (IANA)",
            _system_timezone(system),
            _timezone_problem,
        )
        limit = ctx.decide(
            DOWNLOAD_LIMIT_GB,
            "Ліміт усіх скачувань slate, ГБ",
            _limit_default(ctx, system),
            _positive_int("Ліміт — ціле число гігабайт більше нуля"),
        )
        dolby_vision = ctx.confirm(
            TV_DOLBY_VISION,
            "ТВ показує Dolby Vision?",
            default=_flag(current.get(TV_DOLBY_VISION), default=True),
        )
        mbps = ctx.decide(
            TV_MAX_MBPS,
            "Найбільший бітрейт, який тягне ТВ, Мбіт/с",
            "150",
            _positive_int("Бітрейт — ціле число Мбіт/с більше нуля"),
        )
        remux = ctx.agree(
            REMUX_DV_CONVERT,
            "Ремукс: конвертувати Dolby Vision P7 → P8.1?",
            automatic=_flag(current.get(REMUX_DV_CONVERT), default=False),
        )
        ctx.save(
            {
                TIMEZONE: timezone,
                DOWNLOAD_LIMIT_GB: limit,
                TV_DOLBY_VISION: "true" if dolby_vision else "false",
                TV_MAX_MBPS: mbps,
                REMUX_DV_CONVERT: "true" if remux else "false",
            }
        )

    return Step(
        "params",
        "Часова зона, ліміт скачувань, профіль ТВ, ремукс",
        (TIMEZONE, DOWNLOAD_LIMIT_GB, TV_DOLBY_VISION, TV_MAX_MBPS, REMUX_DV_CONVERT),
        run,
    )


JELLYFIN_URL = "SLATE_JELLYFIN_URL"
JELLYFIN_API_KEY = "SLATE_JELLYFIN_API_KEY"
# Питання, не ключі файлу: логін і пароль адміна не зберігаються.
JELLYFIN_ADMIN_USER = "JELLYFIN_ADMIN_USER"
JELLYFIN_ADMIN_PASSWORD = "JELLYFIN_ADMIN_PASSWORD"  # noqa: S105 — назва питання, не секрет
JELLYFIN_LANGUAGE = "JELLYFIN_LANGUAGE"
JELLYFIN_COUNTRY = "JELLYFIN_COUNTRY"
# Пароль адміна, який вигадав майстер, лежить у файлі налаштувань (читає лише root): людина його не знає.
JELLYFIN_ADMIN_SAVED_USER = "SLATE_JELLYFIN_ADMIN_USER"
JELLYFIN_ADMIN_SAVED_PASSWORD = "SLATE_JELLYFIN_ADMIN_PASSWORD"  # noqa: S105 — назва ключа, не секрет


_JELLYFIN_APP = "slate"
_LOGIN_PROBLEM = (
    "Логін або пароль не підійшли. Спробуй пароль ще раз; помилився в логіні — перерви (Ctrl+C) "
    "і повтори: slate setup jellyfin"
)
# (назва, тип, корінь, підтека): .strm лежать у `movies/` і `shows/` теки .strm (docs/stream.md),
# скачане — у `movies/` і `shows/` теки скачувань (docs/download.md).
_LIBRARIES = (
    ("Фільми", "movies", MEDIA_DIR, "movies"),
    ("Серіали", "tvshows", MEDIA_DIR, "shows"),
    ("Фільми (.strm)", "movies", STRM_DIR, "movies"),
    ("Серіали (.strm)", "tvshows", STRM_DIR, "shows"),
    ("Фільми (скачані)", "movies", DOWNLOADS_DIR, "movies"),
    ("Серіали (скачані)", "tvshows", DOWNLOADS_DIR, "shows"),
)
# Назви бібліотек, які створює крок jellyfin; `slate doctor` шукає їх у Jellyfin.
LIBRARY_NAMES = tuple(name for name, *_ in _LIBRARIES)


def _non_empty(message: str) -> Validator:
    def check(value: str) -> str | None:
        return None if value else message

    return check


@dataclass
class _TvHandoff:
    """Що крок `jellyfin` передає підсумку наприкінці майстра: пароль `tv` показується лише раз."""

    password: str | None = None
    admin_saved: bool = False


def _jellyfin_step(  # noqa: PLR0913, PLR0915, PLR0917 — один крок: адмін, бібліотеки, ключ, tv
    jellyfin: JellyfinServers,
    folders: Folders,
    service_user: str,
    new_password: Callable[[], str],
    new_pin: Callable[[], str],
    handoff: _TvHandoff,
) -> Step:
    def admin_token(ctx: StepContext, url: str) -> tuple[str, dict[str, str]]:
        """Токен адміна й те, що треба записати у файл налаштувань."""
        if not jellyfin.startup_completed(url):
            ctx.say("Jellyfin ще не налаштований: проходжу його стартовий майстер.")
            user = ctx.decide(
                JELLYFIN_ADMIN_USER, "Логін нового адміна Jellyfin", "admin"
            )
            generated: list[str] = []

            def generate() -> str:
                generated[:] = [new_password()]
                return generated[0]

            password = ctx.secret_or_generate(
                JELLYFIN_ADMIN_PASSWORD,
                "Пароль нового адміна Jellyfin",
                generate,
                _non_empty("Пароль не може бути порожнім"),
            )
            language = ctx.decide(JELLYFIN_LANGUAGE, "Мова Jellyfin", "uk")
            country = ctx.decide(JELLYFIN_COUNTRY, "Країна для метаданих", "UA")
            jellyfin.complete_startup(
                url, language=language, country=country, admin=user, password=password
            )
            ctx.say(f"Стартовий майстер пройдено, адмін {user} створений.")
            saved = (
                {
                    JELLYFIN_ADMIN_SAVED_USER: user,
                    JELLYFIN_ADMIN_SAVED_PASSWORD: password,
                }
                if generated
                else {}
            )
            # Одразу: пароль, який вигадав майстер, ніде більше не лежить, а збій далі не повинен його губити.
            ctx.save(saved)
            token = jellyfin.sign_in(url, user, password)
            if token is None:
                raise SetupError(
                    "Jellyfin не пустив щойно створеного адміна. Повтори: slate setup jellyfin"
                )
            return token, saved
        ctx.say("Jellyfin уже налаштований: додам лише відсутнє.")
        user = ctx.ask(JELLYFIN_ADMIN_USER, "Логін адміна Jellyfin", "admin")
        tokens: list[str] = []

        def check(password: str) -> str | None:
            token = jellyfin.sign_in(url, user, password) if password else None
            if token is None:
                return _LOGIN_PROBLEM
            tokens[:] = [token]
            return None

        ctx.secret(JELLYFIN_ADMIN_PASSWORD, "Пароль адміна Jellyfin", check)
        return tokens[0], {}

    def run(ctx: StepContext) -> None:
        current = ctx.current
        media, strm = current.get(MEDIA_DIR), current.get(STRM_DIR)
        if not media or not strm:
            raise SetupError(
                "Спершу пройди крок тек, щоб знати, де медіа й .strm: slate setup folders"
            )
        port = current.get(JELLYFIN_PORT) or DEFAULT_JELLYFIN_PORT
        url = f"http://127.0.0.1:{port}"
        token, saved = admin_token(ctx, url)
        group = current.get(QBIT_GROUP) or "qbittorrent"
        roots = {
            MEDIA_DIR: media,
            STRM_DIR: strm,
            DOWNLOADS_DIR: current.get(DOWNLOADS_DIR) or _DEFAULT_DOWNLOADS,
        }
        existing = jellyfin.library_names(url, token)
        for name, kind, root, subfolder in _LIBRARIES:
            if name in existing:
                ctx.say(f"Бібліотека «{name}» уже є")
                continue
            path = f"{roots[root]}/{subfolder}"
            folders.ensure(path, owner=service_user, group=group, mode=_FOLDER_MODE)
            jellyfin.add_library(url, token, LibrarySpec(name, kind, path))
            ctx.say(f"Додано бібліотеку «{name}» на {path}")
        key = jellyfin.api_key(url, token, _JELLYFIN_APP)
        tv_password = ensure_tv(jellyfin, url, token, new_pin)
        try:
            jellyfin.group_libraries(url, token, TV_USER, LIBRARY_NAMES)
        except SetupError:
            ctx.say(
                f"Не вдалося ввімкнути групування розділів для {TV_USER}: Jellyfin не прийняв налаштування. "
                "Решту кроку виконано; повтори: slate setup jellyfin"
            )
        ctx.save({JELLYFIN_URL: url, JELLYFIN_API_KEY: key, **saved})
        ctx.say(f"Ключ API для slate записано в налаштування ({JELLYFIN_API_KEY}).")
        handoff.admin_saved = bool(saved)
        if tv_password is None:
            ctx.say("Користувач tv для телевізора вже є: його пароль не змінюю.")
        else:
            ctx.say("Створено користувача tv для телевізора.")
        if ctx.guided:
            handoff.password = tv_password
            return
        # Окремий крок підсумку не матиме: пароль показується тут, інакше він загубиться.
        ctx.say(
            "ТВ: відкрий застосунок Jellyfin → «Додати сервер» (він часто знаходить сервер сам)."
        )
        for line in setup_block(
            current.get(LAN_IP) or "<IP сервера>",
            port,
            tv_password,
            current.get(API_PORT),
        ):
            ctx.say(line)

    return Step(
        "jellyfin",
        "Jellyfin: адмін, бібліотеки, ключ API, користувач tv",
        (JELLYFIN_URL, JELLYFIN_API_KEY),
        run,
        secret_keys=(JELLYFIN_API_KEY,),
    )


WEBHOOK_SECRET = "SLATE_JELLYFIN_WEBHOOK_SECRET"  # noqa: S105 — назва ключа, не секрет


def _webhook_step(plugins: JellyfinPlugins, new_secret: Callable[[], str]) -> Step:
    def run(ctx: StepContext) -> None:
        url = ctx.current.get(JELLYFIN_URL)
        key = ctx.current.get(JELLYFIN_API_KEY)
        if not url or not key:
            raise SetupError(
                "Спершу пройди крок Jellyfin (потрібен ключ API): slate setup jellyfin"
            )
        # Наявний секрет лишається: його вже знає плагін, а slate читає з налаштувань.
        secret = ctx.current.get(WEBHOOK_SECRET, "")
        if len(secret) < webhook.MIN_SECRET_LENGTH:
            secret = new_secret()
        port = ctx.current.get(API_PORT) or _DEFAULT_API_PORT
        option = webhook.hook_option(
            f"http://127.0.0.1:{port}/jellyfin/webhook", secret
        )

        def configure() -> None:
            plugin_id = plugins.plugin_id(url, key, webhook.PLUGIN)
            if plugin_id is None:
                ctx.say(f"Ставлю плагін {webhook.PLUGIN} у Jellyfin.")
                plugins.install(url, key, webhook.PLUGIN)
                ctx.say("Перезапускаю Jellyfin, щоб підхопити плагін.")
                plugins.restart(url, key)
                plugin_id = plugins.plugin_id(url, key, webhook.PLUGIN)
                if plugin_id is None:
                    raise SetupError(
                        f"Плагін {webhook.PLUGIN} не з'явився в Jellyfin після перезапуску. "
                        "Повтори: slate setup webhook"
                    )
            merged = webhook.merge(plugins.configuration(url, key, plugin_id), option)
            if merged is None:
                ctx.say("Вебхук slate у плагіні вже налаштований.")
                return
            plugins.set_configuration(url, key, plugin_id, merged)
            ctx.say("Вебхук slate налаштовано: Jellyfin шле подію «переглянуто».")

        _until_up(ctx, "webhook", configure)
        ctx.save({WEBHOOK_SECRET: secret})
        ctx.say(
            f"Секрет вебхука записано в налаштування ({WEBHOOK_SECRET}). "
            "Служби slate підхоплять його при запуску: наприкінці майстра або командою slate setup launch"
        )

    return Step(
        "webhook",
        "Вебхук Jellyfin: плагін і секрет",
        (WEBHOOK_SECRET,),
        run,
        secret_keys=(WEBHOOK_SECRET,),
    )


LID_IGNORE = "SLATE_LID_IGNORE"


def _lid_step(power: LidPower) -> Step:
    def run(ctx: StepContext) -> None:
        if not power.has_lid():
            ctx.say("Це не ноутбук (кришки нема): налаштування сну не чіпаю.")
            return
        keep_awake = ctx.confirm(
            "lid:ignore", "Не засинати, коли закрита кришка?", default=True
        )
        if keep_awake:
            power.keep_awake_when_closed()
            ctx.say(
                "Готово: сервер працює із закритою кришкою, і після перезавантаження теж."
            )
        else:
            ctx.say("Налаштування сну не змінено.")
        ctx.save({LID_IGNORE: "true" if keep_awake else "false"})

    return Step("lid", "Ноутбук: закрита кришка", (LID_IGNORE,), run)


def _launch_step(
    launcher: ServiceLauncher, jellyfin: JellyfinServers | None, handoff: _TvHandoff
) -> Step:
    def start_services(ctx: StepContext) -> list[str]:
        """Перезапускає служби slate з новими налаштуваннями; повертає назви тих, що не запустилися."""
        # Міграції йдуть першими: той самий юніт додає початкових користувачів (SLATE_BOOTSTRAP_USERS).
        units = [MIGRATE, API, WORKER]
        if ctx.current.get(CHAT_CHANNEL) == "telegram":
            units.append(TELEGRAM)
            # `slate install` без каналу не вмикає slate-telegram; без цього бот не стартував би після перезавантаження.
            launcher.enable(TELEGRAM)
        failed: list[str] = []
        for unit in units:
            problem = launcher.restart(unit)
            if problem is None:
                ctx.say(f"{unit} запущена")
                continue
            failed.append(unit)
            ctx.say(
                f"{unit} не запустилася ({problem}). Подивись причину: journalctl -u {unit} -n 50 — "
                "виправ і повтори: slate setup launch"
            )
            if unit == MIGRATE:
                ctx.say("Без міграцій решту служб не запускаю.")
                break
        return failed

    def show_summary(ctx: StepContext, failed: list[str]) -> None:
        if (api_port := ctx.current.get(API_PORT)) and (ip := ctx.current.get(LAN_IP)):
            ctx.say(
                f"Борда slate: http://{ip}:{api_port}/ (з будь-якого пристрою домашньої мережі, без входу)."
            )
        url = ctx.current.get(JELLYFIN_URL)
        if jellyfin is None or not url:
            ctx.say("Jellyfin ще не налаштований: slate setup jellyfin")
            return
        try:
            jellyfin.startup_completed(url)
        except SetupError:
            ctx.say(
                "⚠️ Не готово: Jellyfin не відповідає, тож дані для телевізора показувати рано. "
                "Перевір: systemctl status jellyfin, потім виконай: slate tv"
            )
            return
        ctx.say(
            "Не готово: перевір служби вище. Дані для телевізора вже працюють."
            if failed
            else "✅ Усе готово. На телевізорі відкрий застосунок Jellyfin → «Додати сервер»."
        )
        if handoff.admin_saved:
            ctx.say(
                f"Пароль адміна Jellyfin лежить у {ENV_FILE}, ключ {JELLYFIN_ADMIN_SAVED_PASSWORD} (читає лише root)."
            )
        port = ctx.current.get(JELLYFIN_PORT) or DEFAULT_JELLYFIN_PORT
        ip = ctx.current.get(LAN_IP) or "<IP сервера>"
        # Блок з паролем — останній вивід майстра: після нього нічого не друкується.
        for line in setup_block(ip, port, handoff.password, ctx.current.get(API_PORT)):
            ctx.say(line)
        handoff.password = None

    def run(ctx: StepContext) -> None:
        show_summary(ctx, start_services(ctx))

    return Step("launch", "Запуск служб і підсумок", (), run)


_IMPORT_FOLDER = "IMPORT_FOLDER"
_NO_PEOPLE = (
    "У slate ще нема жодної людини з чату. Спершу напиши будь-що в групу з ботом "
    "(сервіс slate-telegram має працювати), щоб бот запам'ятав людей, і повтори: slate setup import"
)


def _import_step(legacy: LegacyImport) -> Step:
    def run(ctx: StepContext) -> None:
        if not ctx.confirm(
            "import:run",
            "Перенести дані зі старого агента (torrserver-agent)?",
            default=False,
        ):
            return
        folder = ctx.ask(
            _IMPORT_FOLDER,
            "Тека з файлами старого агента (watched.md, series_watch.json, waitlist.json, speed_log.json)",
            None,
            lambda value: None if value else "Вкажи теку",
        )
        found = legacy.inspect(folder)
        people = legacy.chat_people()
        if not people and _external_channel(ctx):
            raise SetupError(_NO_PEOPLE)
        users: dict[str, str] = {}
        owner = None
        if people:
            users = _match_people(ctx, found.names, people)
            if found.has_waitlist:
                owner = _waitlist_owner(ctx, users, people)
        else:
            # Без Telegram людей чату нема: автором усіх записів стає той, хто діє з борди (docs/import.md).
            ctx.say("Telegram не підключено: записи отримає автор дій з борди.")
        ctx.say("Переношу…")
        ctx.say(legacy.run(folder, users, owner))

    # Без ключів: нічого не пишемо у файл, тож крок можна запускати знову (імпорт не дублює записи).
    return Step(
        "import", "Імпорт зі старого агента (необов'язково)", (), run, manual=True
    )


def _external_channel(ctx: StepContext) -> bool:
    """Чи підключено Telegram: людей чату тоді дає він."""
    return ctx.current.get(CHAT_CHANNEL) == "telegram"


def _match_people(
    ctx: StepContext, names: Sequence[str], people: Sequence[ChatPerson]
) -> dict[str, str]:
    """Імена зі старої історії → люди чату; зіставлені самі за іменем, решту питаємо. Повертає лише питані."""
    asked: dict[str, str] = {}
    ids = ", ".join(f"{item.name} ({item.chat_user_id})" for item in people)
    ctx.say("Люди зі старої історії й люди чату:")
    for name in names:
        person = _by_name(people, name)
        if person is None:
            chosen = ctx.ask(
                f"IMPORT_USER:{name}",
                f"Хто в чаті «{name}»? Імʼя чи id. Є: {ids}",
                None,
                lambda value: (
                    None
                    if _find(people, value)
                    else f"Такої людини нема в чаті. Є: {ids}"
                ),
            )
            person = _find(people, chosen)
            if person is None:  # перевірку питання вже пройдено
                raise SetupError(f"Людину «{chosen}» не знайдено в чаті")
            asked[name] = person.chat_user_id
        ctx.say(f"  {name} → {person.name} ({person.chat_user_id})")
    return asked


def _waitlist_owner(
    ctx: StepContext, users: Mapping[str, str], people: Sequence[ChatPerson]
) -> str:
    known = ", ".join(person.name for person in people)

    def check(value: str) -> str | None:
        if value in users or _by_name(people, value) is not None:
            return None
        return f"Такої людини нема в чаті. Є: {known}"

    return ctx.ask(
        "IMPORT_WAITLIST_OWNER",
        "Хто додав старий лист очікування? Імʼя з чату чи зі старої історії",
        None,
        check,
    )


def _by_name(people: Sequence[ChatPerson], name: str) -> ChatPerson | None:
    found = [item for item in people if item.name.lower() == name.lower()]
    return found[0] if len(found) == 1 else None


def _find(people: Sequence[ChatPerson], value: str) -> ChatPerson | None:
    return next(
        (item for item in people if item.chat_user_id == value), _by_name(people, value)
    )


def build_steps(  # noqa: PLR0913 — порти кроків і два параметри
    network: Network,
    folders: Folders,
    firewall: Firewall,
    *,
    qbittorrent: tuple[QBittorrentApi, QBittorrentProfile] | None = None,
    torrserver: TorrServerApi | None = None,
    telegram: TelegramBots | None = None,
    prowlarr: ProwlarrAccess | None = None,
    jellyfin: JellyfinServers | None = None,
    jellyfin_webhook: JellyfinPlugins | None = None,
    new_secret: Callable[[], str] | None = None,
    new_password: Callable[[], str] | None = None,
    new_pin: Callable[[], str] | None = None,
    launcher: ServiceLauncher | None = None,
    power: LidPower | None = None,
    system: SystemInfo | None = None,
    legacy: LegacyImport | None = None,
    ports: PortProbe | None = None,
    group_wait_seconds: float = 60.0,
    service_user: str = "slate",
) -> Sequence[Step]:
    steps = [
        _network_step(network),
        _folders_step(folders, service_user),
        _firewall_step(firewall),
    ]
    if qbittorrent is not None:
        steps.append(
            _qbittorrent_step(
                *qbittorrent,
                firewall,
                new_password or _no_password_generator,
            )
        )
    if torrserver is not None:
        steps.append(_torrserver_step(torrserver))
    if telegram is not None:
        steps.append(_telegram_step(telegram, group_wait_seconds, launcher))
    # Після кроків, які задають порти й сервіси, що вже є в списку відповідей `slate setup <крок>`.
    if ports is not None:
        steps.append(_api_step(firewall, ports, launcher))
    if prowlarr is not None:
        steps.append(
            _prowlarr_step(prowlarr, firewall, new_password or _no_password_generator)
        )
    handoff = _TvHandoff()
    if jellyfin is not None:
        if new_pin is None:
            raise ValueError("Крок jellyfin потребує генератора пароля tv (new_pin)")
        steps.append(
            _jellyfin_step(
                jellyfin,
                folders,
                service_user,
                new_password or _no_password_generator,
                new_pin,
                handoff,
            )
        )
    if jellyfin_webhook is not None:
        if new_secret is None:
            raise ValueError("Крок webhook потребує генератора секретів (new_secret)")
        steps.append(_webhook_step(jellyfin_webhook, new_secret))
    steps.append(_params_step(system))
    if power is not None:
        steps.append(_lid_step(power))
    if legacy is not None:
        steps.append(_import_step(legacy))
    if launcher is not None:
        steps.append(_launch_step(launcher, jellyfin, handoff))
    return tuple(steps)
