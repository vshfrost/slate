"""Юніти systemd і налаштування, які ставить `slate install`."""

from typing import Literal

from application.install import accounting
from application.ports.host import Host, HostError
from domain.identity.channel import REMOVED_CHANNEL, REMOVED_CHANNEL_REFUSAL

ChatChannel = Literal["telegram"]

SERVICE_USER = "slate"
ENV_FILE = "/etc/slate/slate.env"
UNIT_DIR = "/etc/systemd/system"
PYTHON = "/opt/slate/current/venv/bin/python"
# Файл налаштувань містить токени: читає його лише root (systemd передає значення сервісу).
ENV_FILE_MODE = 0o600
UNIT_MODE = 0o644

MIGRATE = "slate-migrate.service"
API = "slate-api.service"
WORKER = "slate-worker.service"
TELEGRAM = "slate-telegram.service"
ADDRESS = "slate-address.service"
ADDRESS_TIMER = "slate-address.timer"
TORRSERVER_WATCH = "slate-torrserver-watch.service"
TORRSERVER_WATCH_TIMER = "slate-torrserver-watch.timer"

SLATE_SERVICES = (API, WORKER, TELEGRAM)
_CHANNEL_KEY = "SLATE_CHAT_CHANNEL"
_CHANNEL_KEYS: dict[ChatChannel, tuple[str, ...]] = {
    "telegram": ("SLATE_TELEGRAM_BOT_TOKEN", "SLATE_TELEGRAM_CHAT_ID"),
}

_SERVICE_COMMON = f"""User={SERVICE_USER}
Group={SERVICE_USER}
EnvironmentFile={ENV_FILE}"""


def _migrate_unit() -> str:
    return f"""[Unit]
Description=Slate: міграції бази й початкові користувачі
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
{_SERVICE_COMMON}
ExecStart={PYTHON} -m bootstrap.migrate
ExecStart={PYTHON} -m bootstrap.users
"""


def _address_unit() -> str:
    # Від root: `slate.env` належить root, а служби slate (користувач slate) його змінити не можуть.
    return f"""[Unit]
Description=Slate: адреса сервера в адресах стрімів
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart={PYTHON} -m bootstrap.refresh_address
"""


def _address_timer() -> str:
    return """[Unit]
Description=Slate: перевіряти, чи не змінився IP сервера

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
"""


def _torrserver_watch_unit() -> str:
    # Від root: перезапускає torrserver.service; служби slate (користувач slate) такого права не мають.
    return f"""[Unit]
Description=Slate: перезапуск завислого TorrServer
After=network-online.target

[Service]
Type=oneshot
StateDirectory=slate-torrserver-watch
ExecStart={PYTHON} -m bootstrap.watch_torrserver
"""


def _torrserver_watch_timer() -> str:
    return """[Unit]
Description=Slate: чи не завис TorrServer

[Timer]
OnBootSec=2min
OnUnitActiveSec=1min

[Install]
WantedBy=timers.target
"""


def _long_running_unit(
    description: str, command: str, *, environment: str = "", service: str = ""
) -> str:
    return f"""[Unit]
Description={description}
Requires={MIGRATE}
After={MIGRATE}

[Service]
{environment}{_SERVICE_COMMON}
ExecStart={PYTHON} {command}
Restart=on-failure
RestartSec=5
{service}
[Install]
WantedBy=multi-user.target
"""


def render_units() -> dict[str, str]:
    """Ім'я файлу юніта → його текст."""
    return {
        MIGRATE: _migrate_unit(),
        API: _long_running_unit(
            "Slate: API",
            "-m uvicorn --factory bootstrap.api:create_app"
            " --host ${SLATE_API_HOST} --port ${SLATE_API_PORT}",
            # Значення з файлу налаштувань перекривають ці типові.
            environment="Environment=SLATE_API_HOST=127.0.0.1 SLATE_API_PORT=8000\n",
        ),
        WORKER: _long_running_unit(
            "Slate: воркер задач",
            "-m bootstrap.worker",
            # Сигнал зупинки — лише воркеру: ffprobe задач, які він ще доробляє, не вбиваємо.
            service="KillMode=mixed\n",
        ),
        TELEGRAM: _long_running_unit(
            "Slate: вхідні повідомлення Telegram", "-m bootstrap.telegram"
        ),
        ADDRESS: _address_unit(),
        ADDRESS_TIMER: _address_timer(),
        TORRSERVER_WATCH: _torrserver_watch_unit(),
        TORRSERVER_WATCH_TIMER: _torrserver_watch_timer(),
    }


def units_to_enable(channel: ChatChannel | None) -> tuple[str, ...]:
    # Міграції окремо не вмикаємо: їх тягне Requires= від кожного сервісу.
    units = (API, WORKER, TELEGRAM) if channel == "telegram" else (API, WORKER)
    return (*units, ADDRESS_TIMER, TORRSERVER_WATCH_TIMER)


def render_env(channel: ChatChannel | None) -> str:
    """Без каналу рядок каналу закоментований: slate працює з бордою, Telegram підключає `slate setup telegram`."""
    chosen = f"{_CHANNEL_KEY}={channel}" if channel else f"# {_CHANNEL_KEY}="
    keys = "".join(f"\n# {key}=" for key in _CHANNEL_KEYS[channel]) if channel else ""
    return f"""# Налаштування slate. Права 0600; `slate install` цей файл не перезаписує.
# Розкоментуй і заповни значення, потім: systemctl start slate-api slate-worker
{chosen}
# SLATE_DATABASE_URL=postgresql+psycopg://slate:<пароль>@127.0.0.1:5432/slate{keys}
# Початкові користувачі `id:роль,id:роль`, роль admin або user.
# SLATE_BOOTSTRAP_USERS=
"""


class ChannelRemoved(Exception):
    """У файлі налаштувань — прибраний канал; текст — порада людині."""


def channel_from_env(text: str | None) -> ChatChannel | None:
    """Канал із файлу налаштувань; нема рядка чи він порожній — `None`, лише борда."""
    for line in (text or "").splitlines():
        key, _, value = line.partition("=")
        if key.strip() == _CHANNEL_KEY:
            return _channel(value.strip())
    return None


def _channel(name: str) -> ChatChannel | None:
    if name == REMOVED_CHANNEL:
        raise ChannelRemoved(REMOVED_CHANNEL_REFUSAL)
    return "telegram" if name == "telegram" else None


class InstallServices:
    def __init__(self, host: Host) -> None:
        self._host = host

    def restart_advice(self) -> str | None:
        """Які працюючі служби треба перезапустити, щоб заробив облік диска й мережі; `None` — жодної."""
        try:
            stale = accounting.units_to_restart(self._host, SLATE_SERVICES)
        except HostError:
            return (
                "Не вдалося перевірити, чи діє облік диска й мережі в працюючих службах. "
                "Перезапусти їх, коли зручно, щоб він запрацював."
            )
        return accounting.restart_advice(stale)

    def execute(self, channel: ChatChannel | None = None) -> ChatChannel | None:
        """Повертає канал, для якого поставлено сервіси; `None` — без каналу, лише борда.

        Канал не вказано — береться з наявного файлу налаштувань, інакше каналу нема.
        Повторний запуск безпечний: юніти й доповнення обліку замінюються тим самим текстом, файл налаштувань не чіпається.
        """
        host = self._host
        # Файл читаємо й з явним каналом: прибраний канал у ньому не дав би службам стартувати.
        configured = channel_from_env(host.read_file(ENV_FILE))
        channel = channel or configured
        if not host.user_exists(SERVICE_USER):
            host.create_system_user(SERVICE_USER)
        host.create_file_if_missing(ENV_FILE, render_env(channel), mode=ENV_FILE_MODE)
        for name, text in render_units().items():
            host.write_file(f"{UNIT_DIR}/{name}", text, mode=UNIT_MODE)
        # Облік диска й мережі для всіх апок: файли служб Jellyfin і Postgres від apt не змінюються.
        accounting.write_dropins(host, SLATE_SERVICES)
        host.reload_units()
        enable = units_to_enable(channel)
        host.enable_units(enable)
        # Таймери адреси й TorrServer легкі й нічого не змінюють, доки все гаразд: стартують одразу.
        host.start_units((ADDRESS_TIMER, TORRSERVER_WATCH_TIMER))
        if TELEGRAM not in enable:
            host.disable_units((TELEGRAM,))
        return channel
