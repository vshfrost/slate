"""`slate doctor`: перевіряє встановлений slate, його сервіси й зв'язки. Нічого не змінює."""

import ipaddress
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.doctor.report import Finding, Report
from application.install.services import ENV_FILE
from application.ports.doctor import (
    BotStanding,
    Database,
    Downloads,
    DownloadUsage,
    Internet,
    JellyfinAdmin,
    Machine,
    NotAdmin,
    ProbeFailed,
    Prowlarr,
    Rejected,
    TelegramProbe,
)
from application.ports.setup import (
    JellyfinPlugins,
    Network,
    ServiceUnavailable,
    TorrServerApi,
)
from application.search.replies import size_text
from application.setup import webhook
from application.setup.steps import LIBRARY_NAMES
from application.setup.wizard import SetupError
from domain.identity.channel import (
    REMOVED_CHANNEL,
    REMOVED_CHANNEL_ADVICE,
    REMOVED_CHANNEL_NOTE,
)

NOT_ROOT = (
    "slate doctor читає службові файли й служби: запусти від root (sudo slate doctor)"
)
NO_ENV = f"Нема {ENV_FILE}: slate ще не встановлено. Що зробити: slate install"

SERVICES = (
    "postgresql",
    "jellyfin",
    "torrserver",
    "prowlarr",
    "flaresolverr",
    "qbittorrent-nox",
    "slate-migrate",
    "slate-api",
    "slate-worker",
)
TELEGRAM_SERVICE = "slate-telegram"

# Типові адреси — ті самі, що в налаштуваннях slate (`bootstrap/settings.py`).
_TORRSERVER_URL = "http://127.0.0.1:8090"
_QBIT_URL = "http://127.0.0.1:8091"
_QBIT_USER = "admin"
_PROWLARR_URL = "http://127.0.0.1:9696"
_JELLYFIN_URL = "http://127.0.0.1:8096"
_TVMAZE_URL = "https://api.tvmaze.com"
_WIKIDATA_URL = "https://query.wikidata.org/sparql"
_API_PORT = "8000"
_DOWNLOAD_LIMIT_GB = 70
_GIB = 1024**3

_FAILURES = (ProbeFailed, ServiceUnavailable, SetupError)
_SECRET_MARKS = ("PASSWORD", "TOKEN", "KEY", "SECRET")
_DATABASE_URL = "SLATE_DATABASE_URL"
_MIN_SECRET = 4
_URL_PASSWORD = re.compile(r"://[^:/@]*:([^@]+)@")
_URL_HOST = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://(?:[^/@]*@)?(\[[^\]]+\]|[^/:?#]+)")
_CRASH_ADVICE = "повтори slate doctor; не минає — перевір журнал: journalctl -xe"
_INTERNET_ADVICE = "перевір інтернет і DNS на сервері (наприклад: curl -sI {url})"
_SLOW_DETAIL = "служба повільна, бітрейт фільмів тимчасово невідомий: {error}"
_SLOW_ADVICE = "нічого робити не треба: пошук працює, тривалість фільму знайдеться, коли служба відповість; повтори slate doctor пізніше"


@dataclass(frozen=True, slots=True)
class Probes:
    machine: Machine
    network: Network
    database: Database
    torrserver: TorrServerApi
    downloads: Downloads
    prowlarr: Prowlarr
    jellyfin: JellyfinAdmin
    plugins: JellyfinPlugins
    internet: Internet
    telegram: TelegramProbe


def _ok(title: str, detail: str = "") -> Finding:
    return Finding("ok", title, detail)


def _problem(title: str, detail: str, advice: str) -> Finding:
    return Finding("problem", title, detail, advice)


def _warning(title: str, detail: str, advice: str) -> Finding:
    return Finding("warning", title, detail, advice)


def _privacy(standing: BotStanding) -> Finding:
    """Норма — Group Privacy ввімкнений і бот не адмін: інакше Telegram віддає йому всю переписку."""
    title = "Privacy mode бота"
    reasons, advice = [], []
    if standing.is_admin:
        reasons.append("бот — адмін групи")
        advice.append("зніми права адміна з бота в групі")
    if standing.sees_group_messages:
        reasons.append("Group Privacy вимкнено")
        advice.append(
            "увімкни: @BotFather → /mybots → бот → Bot Settings → Group Privacy → Turn on "
            "(і додай бота в групу знову)"
        )
    if not reasons:
        return _ok(title, "увімкнено: бот бачить лише команди й відповіді йому")
    return _warning(
        title,
        f"{' і '.join(reasons)}: бачить усі повідомлення групи",
        "; ".join(advice),
    )


def _host(url: str) -> str | None:
    found = _URL_HOST.match(url)
    return found.group(1).strip("[]") if found else None


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


class Doctor:
    def __init__(self, probes: Probes) -> None:
        self._probes = probes

    def run(self) -> Report:
        if not self._probes.machine.is_root():
            return Report(fatal=NOT_ROOT)
        settings = self._probes.machine.settings()
        if settings is None:
            return Report(fatal=NO_ENV)
        checks = _Checks(self._probes, settings)
        findings = checks.run()
        return Report(findings=[checks.redact(finding) for finding in findings])


class _Checks:
    def __init__(self, probes: Probes, settings: Mapping[str, str]) -> None:
        self._p = probes
        self._env = settings
        self._usage: DownloadUsage | None = None
        self._lan: set[str] | None = None
        self._secrets = self._secret_values()

    def _get(self, key: str, default: str = "") -> str:
        return self._env.get(key, "").strip() or default

    def _secret_values(self) -> list[str]:
        values = [
            value
            for key, value in self._env.items()
            if value and (key == _DATABASE_URL or any(m in key for m in _SECRET_MARKS))
        ]
        for url in (self._env.get(_DATABASE_URL, ""),):
            values += _URL_PASSWORD.findall(url)
        return sorted(
            {value for value in values if len(value) >= _MIN_SECRET},
            key=len,
            reverse=True,
        )

    def redact(self, finding: Finding) -> Finding:
        def clean(text: str) -> str:
            for secret in self._secrets:
                text = text.replace(secret, "***")
            return text

        return Finding(
            finding.level,
            clean(finding.title),
            clean(finding.detail),
            clean(finding.advice),
        )

    def run(self) -> list[Finding]:
        findings: list[Finding] = []
        for title, check in (
            ("Служби", self._services),
            ("Postgres", self._database),
            ("TorrServer", self._torrserver),
            ("qBittorrent", self._qbittorrent),
            ("Prowlarr", self._prowlarr),
            ("Jellyfin", self._jellyfin),
            ("TVmaze", self._internet),
            ("Telegram", self._telegram),
            ("Стрім", self._stream),
            ("Вільне місце", self._space),
        ):
            findings += self._guarded(title, check)
        return findings

    @staticmethod
    def _guarded(title: str, check: Callable[[], list[Finding]]) -> list[Finding]:
        """Збій однієї перевірки — проблема в її рядку; решта виконується. У текст іде лише тип помилки."""
        try:
            return check()
        except Exception as error:
            return [
                _problem(
                    title,
                    f"перевірка не вдалася ({type(error).__name__})",
                    _CRASH_ADVICE,
                )
            ]

    # --- служби й база ---------------------------------------------------------

    def _services(self) -> list[Finding]:
        names = list(SERVICES)
        if self._get("SLATE_CHAT_CHANNEL") == "telegram":
            names.append(TELEGRAM_SERVICE)
        findings = []
        for name in names:
            title = f"Служба {name}"
            try:
                active = self._p.machine.unit_active(name)
            except SetupError as error:
                findings.append(_problem(title, str(error), f"systemctl status {name}"))
                continue
            findings.append(
                _ok(title, "працює")
                if active
                else _problem(title, "не працює", f"systemctl status {name}")
            )
        return findings

    def _database(self) -> list[Finding]:
        url = self._get(_DATABASE_URL)
        if not url:
            return [_problem("Postgres", f"не задано {_DATABASE_URL}", "slate install")]
        try:
            current = self._p.database.current_revisions(url)
        except ProbeFailed as error:
            return [
                _problem(
                    "Postgres", f"не відповідає: {error}", "systemctl status postgresql"
                )
            ]
        heads = self._p.database.installed_heads()
        findings = [_ok("Postgres", "відповідає")]
        if set(current) == set(heads):
            findings.append(
                _ok("Міграції бази", f"ревізія {', '.join(heads)} — остання")
            )
        else:
            now = ", ".join(current) or "без міграцій"
            findings.append(
                _problem(
                    "Міграції бази",
                    f"база на ревізії {now}, а остання міграція встановленої версії — {', '.join(heads)}",
                    "systemctl restart slate-migrate",
                )
            )
        return findings

    # --- сервіси -----------------------------------------------------------------

    def _torrserver(self) -> list[Finding]:
        url = self._get("SLATE_TORRSERVER_URL", _TORRSERVER_URL)
        try:
            self._p.torrserver.torrents(url)
        except _FAILURES:
            return [
                _problem(
                    "TorrServer",
                    "не віддає список торентів",
                    "systemctl status torrserver (адреса не та — slate setup torrserver)",
                )
            ]
        return [_ok("TorrServer", "віддає список торентів")]

    def _qbittorrent(self) -> list[Finding]:
        password = self._get("SLATE_QBIT_PASSWORD")
        if not password:
            return [
                _problem(
                    "qBittorrent",
                    "не задано SLATE_QBIT_PASSWORD",
                    "slate setup qbittorrent",
                )
            ]
        url = self._get("SLATE_QBIT_URL", _QBIT_URL)
        try:
            self._usage = self._p.downloads.usage(
                url, self._get("SLATE_QBIT_USER", _QBIT_USER), password
            )
        except Rejected:
            return [
                _problem(
                    "qBittorrent",
                    "не приймає логін і пароль",
                    "slate setup qbittorrent",
                )
            ]
        except ProbeFailed as error:
            return [
                _problem(
                    "qBittorrent",
                    f"не відповідає: {error}",
                    "systemctl status qbittorrent-nox",
                )
            ]
        return [_ok("qBittorrent", "відповідає, логін і пароль прийнято")]

    def _prowlarr(self) -> list[Finding]:
        key = self._get("SLATE_PROWLARR_API_KEY")
        if not key:
            return [
                _problem(
                    "Prowlarr",
                    "не задано SLATE_PROWLARR_API_KEY",
                    "slate setup prowlarr",
                )
            ]
        try:
            enabled = self._p.prowlarr.enabled_indexers(
                self._get("SLATE_PROWLARR_URL", _PROWLARR_URL), key
            )
        except Rejected:
            return [_problem("Prowlarr", "не приймає ключ", "slate setup prowlarr")]
        except ProbeFailed as error:
            return [
                _problem(
                    "Prowlarr", f"не відповідає: {error}", "systemctl status prowlarr"
                )
            ]
        findings = [_ok("Prowlarr", "відповідає, ключ прийнято")]
        if enabled:
            findings.append(_ok("Індексатори Prowlarr", f"ввімкнено: {enabled}"))
        else:
            findings.append(
                _problem(
                    "Індексатори Prowlarr",
                    "нема жодного ввімкненого індексатора",
                    "додай індексатор: slate setup prowlarr",
                )
            )
        return findings

    def _jellyfin(self) -> list[Finding]:
        key = self._get("SLATE_JELLYFIN_API_KEY")
        if not key:
            return [
                _problem(
                    "Jellyfin",
                    "не задано SLATE_JELLYFIN_API_KEY",
                    "slate setup jellyfin",
                )
            ]
        url = self._get("SLATE_JELLYFIN_URL", _JELLYFIN_URL)
        try:
            names = self._p.jellyfin.library_names(url, key)
        except (Rejected, NotAdmin) as error:
            return [_problem("Jellyfin", str(error), "slate setup jellyfin")]
        except ProbeFailed as error:
            return [
                _problem(
                    "Jellyfin", f"не відповідає: {error}", "systemctl status jellyfin"
                )
            ]
        findings = [_ok("Jellyfin", "відповідає, ключ має права адміна")]
        missing = [name for name in LIBRARY_NAMES if name not in names]
        if missing:
            listed = ", ".join(f"«{name}»" for name in missing)
            findings.append(
                _problem(
                    "Бібліотеки Jellyfin", f"бракує: {listed}", "slate setup jellyfin"
                )
            )
        else:
            findings.append(_ok("Бібліотеки Jellyfin", "усі шість на місці"))
        return findings + self._webhook(url, key)

    def _webhook(self, url: str, key: str) -> list[Finding]:
        title, advice = "Вебхук Jellyfin", "slate setup webhook"
        secret = self._get("SLATE_JELLYFIN_WEBHOOK_SECRET")
        if len(secret) < webhook.MIN_SECRET_LENGTH:
            return [
                _problem(
                    title, "секрет не задано (SLATE_JELLYFIN_WEBHOOK_SECRET)", advice
                )
            ]
        port = self._get("SLATE_API_PORT", _API_PORT)
        option = webhook.hook_option(
            f"http://127.0.0.1:{port}/jellyfin/webhook", secret
        )
        try:
            plugin_id = self._p.plugins.plugin_id(url, key, webhook.PLUGIN)
            if plugin_id is None:
                return [_problem(title, f"нема плагіна {webhook.PLUGIN}", advice)]
            configuration = self._p.plugins.configuration(url, key, plugin_id)
        except _FAILURES:
            return [
                _problem(
                    title,
                    f"не вдалося прочитати налаштування плагіна {webhook.PLUGIN}",
                    "systemctl status jellyfin",
                )
            ]
        if webhook.merge(configuration, option) is not None:
            return [
                _problem(
                    title,
                    f"запис {webhook.HOOK_NAME} у плагіні не збігається з slate.env",
                    advice,
                )
            ]
        return [
            _ok(
                title,
                f"плагін {webhook.PLUGIN} і запис {webhook.HOOK_NAME} налаштовані",
            )
        ]

    def _internet(self) -> list[Finding]:
        """Wikidata мовчить, а TVmaze відповідає, — Wikidata повільна, а не інтернет зламаний."""
        results: list[tuple[str, str, str | None]] = []
        for title, base, probe in (
            (
                "TVmaze",
                self._get("SLATE_TVMAZE_URL", _TVMAZE_URL),
                self._p.internet.tvmaze,
            ),
            (
                "Wikidata",
                self._get("SLATE_WIKIDATA_URL", _WIKIDATA_URL),
                self._p.internet.wikidata,
            ),
        ):
            try:
                probe(base)
            except ProbeFailed as error:
                results.append((title, base, str(error)))
            else:
                results.append((title, base, None))
        tvmaze_answers = results[0][2] is None
        findings = []
        for title, base, failure in results:
            if failure is None:
                findings.append(_ok(title, "відповідає"))
            elif title == "Wikidata" and tvmaze_answers:
                findings.append(
                    _warning(title, _SLOW_DETAIL.format(error=failure), _SLOW_ADVICE)
                )
            else:
                findings.append(
                    _problem(
                        title,
                        f"не відповідає: {failure}",
                        _INTERNET_ADVICE.format(url=base),
                    )
                )
        return findings

    # --- Telegram ----------------------------------------------------------------

    def _telegram(self) -> list[Finding]:
        channel = self._get("SLATE_CHAT_CHANNEL")
        if channel != "telegram":
            finding = (
                _problem("Telegram", REMOVED_CHANNEL_NOTE, REMOVED_CHANNEL_ADVICE)
                if channel == REMOVED_CHANNEL
                else _ok("Telegram", "пропущено: Telegram не підключено")
            )
            return [finding]
        token = self._get("SLATE_TELEGRAM_BOT_TOKEN")
        chat = self._get("SLATE_TELEGRAM_CHAT_ID")
        findings = []
        if not token:
            findings.append(
                _problem(
                    "Токен Telegram",
                    "не задано SLATE_TELEGRAM_BOT_TOKEN",
                    "slate setup telegram",
                )
            )
        if not chat:
            findings.append(
                _problem(
                    "Бот у групі Telegram",
                    "не задано SLATE_TELEGRAM_CHAT_ID",
                    "slate setup telegram",
                )
            )
        if not token or not chat:
            return findings
        try:
            standing = self._p.telegram.standing(token, chat)
        except ProbeFailed as error:
            return [
                _problem(
                    "Токен Telegram",
                    f"Telegram не відповідає: {error}",
                    "перевір інтернет і DNS на сервері",
                )
            ]
        if standing is None:
            return [
                _problem("Токен Telegram", "токен недійсний", "slate setup telegram")
            ]
        findings = [_ok("Токен Telegram", f"діє, бот @{standing.username}")]
        if not standing.in_group:
            findings.append(
                _problem(
                    "Бот у групі Telegram",
                    f"бота @{standing.username} нема в групі {chat}",
                    "додай бота в групу з SLATE_TELEGRAM_CHAT_ID або виправ id: slate setup telegram",
                )
            )
            return findings
        findings.append(_ok("Бот у групі Telegram", f"бот у групі {chat}"))
        findings.append(_privacy(standing))
        return findings

    # --- стрім і місце -----------------------------------------------------------

    def _lan_addresses(self) -> set[str]:
        if self._lan is None:
            self._lan = {item.address for item in self._p.network.lan_addresses()}
        return self._lan

    def _stream(self) -> list[Finding]:
        base = self._get("SLATE_STREAM_BASE_URL")
        folder = self._get("SLATE_STRM_DIR")
        findings: list[Finding] = []
        missing = [
            key
            for key, value in (
                ("SLATE_STREAM_BASE_URL", base),
                ("SLATE_STRM_DIR", folder),
            )
            if not value
        ]
        if missing:
            findings.append(
                _warning(
                    "Стрім",
                    f"стрім не налаштовано: не задано {', '.join(missing)}",
                    f"задай {', '.join(missing)} у {ENV_FILE} і перезапусти: systemctl restart slate-api slate-worker",
                )
            )
        if base:
            findings.append(self._stream_address(base))
        if folder:
            findings.append(self._strm_files(folder))
        return findings

    def _stream_address(self, base: str) -> Finding:
        title = "Адреса стріму"
        host = _host(base)
        if host is None:
            return _warning(
                title,
                "SLATE_STREAM_BASE_URL не схожа на адресу http://…",
                f"виправ SLATE_STREAM_BASE_URL у {ENV_FILE}",
            )
        if not _is_ip(host):
            return _ok(
                title, f"{host} — ім'я хоста, порівняння з LAN-адресами пропущено"
            )
        lan = self._lan_addresses()
        if host in lan:
            return _ok(title, f"{host} — LAN-адреса сервера")
        return _warning(
            title,
            f"{host} — не LAN-адреса сервера (зараз: {', '.join(sorted(lan)) or 'нема'})",
            f"виправ SLATE_STREAM_BASE_URL у {ENV_FILE} і перезапусти: systemctl restart slate-worker",
        )

    def _strm_files(self, folder: str) -> Finding:
        title = "Файли .strm"
        lines = self._p.machine.strm_streams(folder)
        if not lines:
            return _ok(title, "ще нема")
        lan = self._lan_addresses()
        stale = 0
        for line in lines:
            host = _host(line)
            if host is not None and _is_ip(host) and host not in lan:
                stale += 1
        if not stale:
            return _ok(title, f"усі {len(lines)} ведуть на адресу сервера")
        return _warning(
            title,
            f"{stale} з {len(lines)} ведуть на IP, якого нема серед LAN-адрес сервера "
            f"({', '.join(sorted(lan)) or 'нема'})",
            "виправ SLATE_STREAM_BASE_URL і створи ці .strm наново: прибери стрім у чаті slate (/now) і додай його знову",
        )

    def _limit_gb(self) -> int:
        """Ліміт з налаштувань у базі; бази чи значення нема — типові 70 ГБ (збій бази окремо видно в рядку «Postgres»)."""
        url = self._get(_DATABASE_URL)
        if not url:
            return _DOWNLOAD_LIMIT_GB
        try:
            stored = self._p.database.download_limit_gb(url)
        except ProbeFailed:
            return _DOWNLOAD_LIMIT_GB
        return stored if stored is not None and stored > 0 else _DOWNLOAD_LIMIT_GB

    def _space(self) -> list[Finding]:
        usage = self._usage
        if usage is None or usage.free_bytes is None:
            return []
        limit = self._limit_gb()
        left = limit * _GIB - usage.used_bytes
        free = usage.free_bytes
        if left > 0 and free < left:
            return [
                _warning(
                    "Вільне місце",
                    f"вільно {size_text(free)}, а до ліміту скачувань лишилося {size_text(left)} "
                    f"(ліміт {limit} ГБ, скачано {size_text(usage.used_bytes)})",
                    "звільни місце на диску або зменш ліміт скачувань у кабінеті (Налаштування → Місце й телевізор)",
                )
            ]
        return [
            _ok(
                "Вільне місце",
                f"вільно {size_text(free)}, до ліміту скачувань лишилося {size_text(max(left, 0))}",
            )
        ]
