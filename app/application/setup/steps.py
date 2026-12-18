"""Кроки майстра: мережа, теки, фаєрвол, TMDB, Telegram, параметри."""

import ipaddress
from collections.abc import Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from application.ports.setup import (
    BotInfo,
    Firewall,
    FirewallRule,
    Folders,
    JellyfinServers,
    LibrarySpec,
    Network,
    TelegramBots,
    TmdbKeys,
)
from application.setup.wizard import SetupError, Step, StepContext, Validator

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


_GROUP_ATTEMPTS = 3
_TMDB_SKIPPED = (
    "Ключ TMDB пропущено: пошук працюватиме без постерів і без другої мови назви. "
    "Додати ключ потім: slate setup tmdb"
)
_PRIVACY_REMINDER = (
    "⚠️ У бота ввімкнений privacy mode: він не бачить звичайних повідомлень групи. "
    "Вимкни його: @BotFather → /mybots → твій бот → Bot Settings → Group Privacy → Turn off "
    "(після цього вилучи бота з групи й додай знову) — або зроби бота адміном групи."
)
_SILENCE_HINT = (
    "Повідомлення не дійшло. Перевір: бот доданий у групу; privacy mode вимкнений (@BotFather → Group Privacy) "
    "або бот — адмін групи; ти пишеш саме в групу, а не боту в особисті; у бота нема webhook."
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


def _tmdb_step(tmdb: TmdbKeys) -> Step:
    def check(key: str) -> str | None:
        if not key or tmdb.is_valid(key):
            return None
        return "Ключ не підійшов: TMDB його відхилив. Це ключ API v3 зі сторінки themoviedb.org/settings/api. Спробуй ще раз або Enter, щоб пропустити"

    def run(ctx: StepContext) -> None:
        key = ctx.secret(TMDB_API_KEY, "Ключ TMDB (API v3), Enter — пропустити", check)
        if not key:
            ctx.say(_TMDB_SKIPPED)
        ctx.save({TMDB_API_KEY: key})

    return Step("tmdb", "Ключ TMDB", (TMDB_API_KEY,), run, secret_keys=(TMDB_API_KEY,))


def _telegram_step(telegram: TelegramBots, group_wait_seconds: float) -> Step:
    def run(ctx: StepContext) -> None:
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
        if not bot.sees_group_messages:
            ctx.say(_PRIVACY_REMINDER)
        ctx.say(
            "Додай бота в групу й напиши там будь-що — я запам'ятаю групу, а автора зроблю admin."
        )
        for _ in range(_GROUP_ATTEMPTS):
            message = telegram.wait_for_group_message(token, group_wait_seconds)
            if message is not None:
                break
            ctx.say(_SILENCE_HINT)
        else:
            raise SetupError(
                "Повідомлення з групи не прийшло. Перевір пункти вище й повтори: slate setup telegram"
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

    return Step(
        "telegram",
        "Бот Telegram і група",
        (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID),
        run,
        secret_keys=(TELEGRAM_BOT_TOKEN,),
    )


def _params_step() -> Step:
    def run(ctx: StepContext) -> None:
        current = ctx.current
        timezone = ctx.ask(
            TIMEZONE, "Часова зона (IANA)", "Europe/Kyiv", _timezone_problem
        )
        limit = ctx.ask(
            DOWNLOAD_LIMIT_GB,
            "Ліміт усіх скачувань slate, ГБ",
            "70",
            _positive_int("Ліміт — ціле число гігабайт більше нуля"),
        )
        dolby_vision = ctx.confirm(
            TV_DOLBY_VISION,
            "ТВ показує Dolby Vision?",
            default=_flag(current.get(TV_DOLBY_VISION), default=True),
        )
        mbps = ctx.ask(
            TV_MAX_MBPS,
            "Найбільший бітрейт, який тягне ТВ, Мбіт/с",
            "150",
            _positive_int("Бітрейт — ціле число Мбіт/с більше нуля"),
        )
        remux = ctx.confirm(
            REMUX_DV_CONVERT,
            "Ремукс: конвертувати Dolby Vision P7 → P8.1?",
            default=_flag(current.get(REMUX_DV_CONVERT), default=False),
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


_JELLYFIN_APP = "slate"
_LOGIN_PROBLEM = (
    "Логін або пароль не підійшли. Спробуй пароль ще раз; помилився в логіні — перерви (Ctrl+C) "
    "і повтори: slate setup jellyfin"
)
# (назва, тип, корінь, підтека): .strm лежать у `movies/` і `shows/` теки .strm (docs/stream.md).
_LIBRARIES = (
    ("Фільми", "movies", MEDIA_DIR, "movies"),
    ("Серіали", "tvshows", MEDIA_DIR, "shows"),
    ("Фільми (.strm)", "movies", STRM_DIR, "movies"),
    ("Серіали (.strm)", "tvshows", STRM_DIR, "shows"),
)


def _non_empty(message: str) -> Validator:
    def check(value: str) -> str | None:
        return None if value else message

    return check


def _jellyfin_step(
    jellyfin: JellyfinServers, folders: Folders, service_user: str
) -> Step:
    def admin_token(ctx: StepContext, url: str) -> str:
        if not jellyfin.startup_completed(url):
            ctx.say("Jellyfin ще не налаштований: проходжу його стартовий майстер.")
            user = ctx.ask(JELLYFIN_ADMIN_USER, "Логін нового адміна Jellyfin", "admin")
            password = ctx.secret(
                JELLYFIN_ADMIN_PASSWORD,
                "Пароль нового адміна Jellyfin",
                _non_empty("Пароль не може бути порожнім"),
            )
            language = ctx.ask(JELLYFIN_LANGUAGE, "Мова Jellyfin", "uk")
            country = ctx.ask(JELLYFIN_COUNTRY, "Країна для метаданих", "UA")
            jellyfin.complete_startup(
                url, language=language, country=country, admin=user, password=password
            )
            ctx.say(f"Стартовий майстер пройдено, адмін {user} створений.")
            token = jellyfin.sign_in(url, user, password)
            if token is None:
                raise SetupError(
                    "Jellyfin не пустив щойно створеного адміна. Повтори: slate setup jellyfin"
                )
            return token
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
        return tokens[0]

    def run(ctx: StepContext) -> None:
        current = ctx.current
        media, strm = current.get(MEDIA_DIR), current.get(STRM_DIR)
        if not media or not strm:
            raise SetupError(
                "Спершу пройди крок тек, щоб знати, де медіа й .strm: slate setup folders"
            )
        port = current.get(JELLYFIN_PORT) or _DEFAULT_JELLYFIN_PORT
        url = f"http://127.0.0.1:{port}"
        token = admin_token(ctx, url)
        group = current.get(QBIT_GROUP) or "qbittorrent"
        roots = {MEDIA_DIR: media, STRM_DIR: strm}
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
        ctx.save({JELLYFIN_URL: url, JELLYFIN_API_KEY: key})
        ctx.say(f"Ключ API для slate записано в налаштування ({JELLYFIN_API_KEY}).")
        server = f"http://{current.get(LAN_IP) or '<IP сервера>'}:{port}"
        ctx.say(
            f"ТВ: відкрий застосунок Jellyfin → «Додати сервер» (він часто знаходить сервер сам) → "
            f"адреса {server} → увійди користувачем Jellyfin. "
            "Окремого користувача для ТВ створи в Jellyfin: Панель керування → Користувачі."
        )

    return Step(
        "jellyfin",
        "Jellyfin: адмін, бібліотеки, ключ API",
        (JELLYFIN_URL, JELLYFIN_API_KEY),
        run,
        secret_keys=(JELLYFIN_API_KEY,),
    )


def build_steps(  # noqa: PLR0913 — порти кроків і два параметри
    network: Network,
    folders: Folders,
    firewall: Firewall,
    *,
    tmdb: TmdbKeys | None = None,
    telegram: TelegramBots | None = None,
    jellyfin: JellyfinServers | None = None,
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
    if jellyfin is not None:
        steps.append(_jellyfin_step(jellyfin, folders, service_user))
    steps.append(_params_step())
    return tuple(steps)
