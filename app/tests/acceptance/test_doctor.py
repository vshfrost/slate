"""Кроки для features/doctor_services.feature, doctor_telegram_stream.feature і doctor_output.feature."""

from pathlib import Path

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.doctor.run import Doctor
from application.settings.desk import SettingsDesk
from bootstrap.doctor import build_probes
from infrastructure.db.unit_of_work import unit_of_work_factory
from tests.support.clock import FakeClock
from tests.support.doctor import (
    DATABASE_PASSWORD,
    GIB,
    SECRETS,
    Entry,
    World,
    parse_output,
)
from tests.support.setup import FakeNetwork
from tests.support.webhook_plugin import OLD_TEMPLATE_B64

scenarios("features/doctor_services.feature")
scenarios("features/doctor_telegram_stream.feature")
scenarios("features/doctor_output.feature")

# Назва сервісу в кроках → частина адреси його запитів.
ADDRESS = {
    "torrserver": ":8090",
    "qbittorrent": ":8080",
    "prowlarr": ":9696",
    "jellyfin": ":8096",
    "tvmaze": "api.tvmaze.com",
    "wikidata": "query.wikidata.org",
    "telegram": "api.telegram.org",
}
# Єдині запити doctor, що не GET: вони теж лише читають (список торентів, вхід, getMe, getChatMember).
READING_POSTS = ("/torrents", "/auth/login", "/getMe", "/getChatMember")


@pytest.fixture
def world(tmp_path: Path) -> World:
    (tmp_path / "strm").mkdir()
    return World(root=tmp_path)


def _entries(world: World) -> list[Entry]:
    return parse_output(world.output)


def _title(entry: Entry) -> str:
    return entry.text.split(": ", 1)[0]


def _find(world: World, title: str) -> Entry:
    found = [entry for entry in _entries(world) if _title(entry) == title]
    assert len(found) == 1, f"рядків «{title}»: {len(found)}\n{world.output}"
    return found[0]


def _secret_values(world: World) -> list[str]:
    return [
        value
        for key, value in world.env.items()
        if value and any(mark in key for mark in ("KEY", "TOKEN", "PASSWORD", "SECRET"))
    ] + [DATABASE_PASSWORD, *SECRETS.values()]


@given("сервер налаштований як слід")
def healthy_server(world: World) -> None:
    assert world.euid == 0


@given(parsers.parse('служба "{name}" не працює'))
def unit_inactive(world: World, name: str) -> None:
    world.inactive.add(name)


@given(parsers.parse('канал чату "{channel}"'))
def chat_channel(world: World, channel: str) -> None:
    world.env["SLATE_CHAT_CHANNEL"] = channel


@given("Telegram не підключено")
def no_telegram(world: World) -> None:
    for key in (
        "SLATE_CHAT_CHANNEL",
        "SLATE_TELEGRAM_BOT_TOKEN",
        "SLATE_TELEGRAM_CHAT_ID",
    ):
        world.env.pop(key, None)


@given(parsers.parse("qBittorrent налаштований на порту {port:d}"))
def qbittorrent_on_port(world: World, port: int) -> None:
    world.move_qbit(port)


@given("Postgres не відповідає")
def postgres_down(world: World) -> None:
    world.database.down = True


@given(
    parsers.parse(
        'база на ревізії "{current}", а остання міграція встановленої версії "{head}"'
    )
)
def database_behind(world: World, current: str, head: str) -> None:
    world.database.current = (current,)
    world.database.heads = (head,)


@given("база без жодної міграції")
def database_empty(world: World) -> None:
    world.database.current = ()


@given("перевірка бази падає несподіваною помилкою з паролем бази")
def database_crashes(world: World) -> None:
    world.database.crash = True


@given("база — справжній Postgres із міграціями до head")
def real_database(world: World, database_url: str) -> None:
    world.real_database = True
    world.env["SLATE_DATABASE_URL"] = database_url


@given("база — справжній порожній Postgres")
def real_empty_database(world: World, scratch_url: str) -> None:
    world.real_database = True
    world.env["SLATE_DATABASE_URL"] = scratch_url


@given(parsers.parse('сервіс "{name}" не відповідає'))
def service_down(world: World, name: str) -> None:
    world.down.add(name)


@given(parsers.parse('сервіс "{name}" не встигає відповісти'))
def service_slow(world: World, name: str) -> None:
    world.slow.add(name)


@given(parsers.parse('сервіс "{name}" відповідає помилкою сервера'))
def service_failing(world: World, name: str) -> None:
    world.failing.add(name)


@given("усі сервіси не відповідають")
def everything_down(world: World) -> None:
    world.down.update(ADDRESS)
    world.database.down = True


@given("qBittorrent приймає інший пароль, ніж у slate.env")
def qbit_other_password(world: World) -> None:
    world.qbit_login = (world.qbit_login[0], "another-password")


@given("Prowlarr приймає інший ключ, ніж у slate.env")
def prowlarr_other_key(world: World) -> None:
    world.env["SLATE_PROWLARR_API_KEY"] = "stale-prowlarr-key"


@given("у Prowlarr лише вимкнений індексатор")
def prowlarr_disabled_indexer(world: World) -> None:
    world.indexers = [{"name": "Rutor", "enable": False, "privacy": "public"}]


@given("у Prowlarr ввімкнений лише приватний індексатор")
def prowlarr_private_indexer(world: World) -> None:
    world.indexers = [{"name": "Toloka", "enable": True, "privacy": "private"}]


@given("Jellyfin не знає ключа зі slate.env")
def jellyfin_unknown_key(world: World) -> None:
    world.env["SLATE_JELLYFIN_API_KEY"] = "stale-jellyfin-key"


@given("ключ Jellyfin без прав адміна")
def jellyfin_plain_user(world: World) -> None:
    world.jellyfin_keys = {world.env["SLATE_JELLYFIN_API_KEY"]: "user"}


@given(parsers.parse('у Jellyfin нема бібліотеки "{name}"'))
def jellyfin_no_library(world: World, name: str) -> None:
    world.libraries.discard(name)


@given("у Jellyfin нема плагіна Webhook")
def jellyfin_no_webhook(world: World) -> None:
    world.plugins = []


@given("запис slate у плагіні Webhook має інший секрет")
def webhook_other_secret(world: World) -> None:
    option = world.expected_webhook()
    option["Headers"] = [{"Key": "Authorization", "Value": "Bearer another-secret"}]
    world.webhook_options = [option]


@given("запис slate у плагіні Webhook веде на іншу адресу")
@when("запис slate у плагіні Webhook веде на іншу адресу")
def webhook_other_uri(world: World) -> None:
    world.webhook_options[0]["WebhookUri"] = "http://127.0.0.1:9999/jellyfin/webhook"


@given("запис slate у плагіні Webhook слухає іншу подію")
@when("запис slate у плагіні Webhook слухає іншу подію")
def webhook_other_event(world: World) -> None:
    world.webhook_options[0]["NotificationTypes"] = ["ItemAdded"]


@given("запис slate у плагіні Webhook має старий шаблон")
@when("запис slate у плагіні Webhook має старий шаблон")
def webhook_old_template(world: World) -> None:
    world.webhook_options[0]["Template"] = OLD_TEMPLATE_B64


@given("у плагіні Webhook нема запису slate")
def webhook_no_record(world: World) -> None:
    world.webhook_options = []


@given("у плагіні Webhook є ще чужий вебхук")
def webhook_foreign(world: World) -> None:
    world.webhook_options.append(
        {"WebhookName": "other", "WebhookUri": "http://example.test/hook"}
    )


@given(parsers.parse('у налаштуваннях "{key}" порожньо'))
def setting_empty(world: World, key: str) -> None:
    world.env[key] = ""


@given("Telegram не знає токена")
def telegram_unknown_token(world: World) -> None:
    world.unknown_telegram_token()


@given("бота нема в групі")
def bot_not_in_group(world: World) -> None:
    world.bot_status = None


@given(parsers.parse('статус бота в групі "{status}"'))
def bot_status(world: World, status: str) -> None:
    world.bot_status = status


@given("у бота вимкнено privacy mode")
def privacy_mode_off(world: World) -> None:
    world.bot_sees_all = True


@given(parsers.parse('LAN-адреса сервера "{address}"'))
def lan_address(world: World, address: str) -> None:
    world.lan = [address]


@given(parsers.parse('адреса стріму "{url}"'))
def stream_url(world: World, url: str) -> None:
    world.env["SLATE_STREAM_BASE_URL"] = url


def _write_strm(world: World, name: str, line: str) -> None:
    folder = world.root / "strm" / "movies" / name
    folder.mkdir(parents=True)
    (folder / f"{name}.strm").write_text(line)


@given(parsers.parse('у теці .strm є {count:d} файли з адресою "{url}"'))
@given(parsers.parse('у теці .strm є {count:d} файл з адресою "{url}"'))
def strm_files(world: World, count: int, url: str) -> None:
    existing = len(list((world.root / "strm").rglob("*.strm")))
    for number in range(existing, existing + count):
        _write_strm(
            world, f"Film {number}", f"{url}/stream?link=abc{number}&index=1&play"
        )


@given(parsers.parse('у теці .strm є чужий файл з адресою "{url}"'))
def foreign_strm(world: World, url: str) -> None:
    _write_strm(world, "Foreign", url)


@given(
    parsers.parse(
        "вільного місця {free:d} ГБ, скачування slate займають {used:d} ГБ, ліміт {limit:d} ГБ"
    )
)
def disk_space(world: World, free: int, used: int, limit: int) -> None:
    world.qbit_free = free * GIB
    world.qbit_torrents.append({"category": "slate", "size": used * GIB})
    world.database.limit_gb = limit


@given(parsers.parse("у slate.env ще лишився ліміт скачувань {limit:d} ГБ"))
def stale_limit(world: World, limit: int) -> None:
    world.env["SLATE_DOWNLOAD_LIMIT_GB"] = str(limit)


@given(
    parsers.parse("вільного місця {free:d} ГБ, скачування slate займають {used:d} ГБ")
)
def disk_space_no_limit(world: World, free: int, used: int) -> None:
    world.qbit_free = free * GIB
    world.qbit_torrents.append({"category": "slate", "size": used * GIB})


@given(
    parsers.parse(
        "вільного місця {free:d} ГБ, скачування slate займають {used:d} ГБ, ліміт {limit:d} ГБ у справжній базі"
    )
)
def disk_space_real_database(
    world: World,
    portal: BlockingPortal,
    engine: AsyncEngine,
    clock: FakeClock,
    free: int,
    used: int,
    limit: int,
) -> None:
    world.qbit_free = free * GIB
    world.qbit_torrents.append({"category": "slate", "size": used * GIB})
    desk = SettingsDesk(uow=unit_of_work_factory(engine), clock=clock)
    portal.call(desk.change, {"download_limit_gb": limit})


@given(parsers.parse("у qBittorrent є торент іншої категорії розміром {size:d} ГБ"))
def foreign_torrent(world: World, size: int) -> None:
    world.qbit_torrents.append({"category": "movies", "size": size * GIB})


@given("запуск не від root")
def not_root(world: World) -> None:
    world.euid = 1000


@given("файлу slate.env нема")
def no_env_file(world: World) -> None:
    world.env_exists = False


@when("запускають slate doctor")
@when("запускають slate doctor ще раз")
def run_doctor(world: World) -> None:
    world.write_env()
    world.env_before = world.env_path.read_bytes() if world.env_path.exists() else None
    probes = build_probes(
        str(world.env_path),
        urlopen=world.web.urlopen,
        systemctl=world.systemctl,
        geteuid=world.geteuid,
        network=FakeNetwork(world.lan_addresses()),
        database=None if world.real_database else world.database,
    )
    report = Doctor(probes).run()
    world.output = report.render()
    world.code = report.exit_code


@then(parsers.re(r'рядок "(?P<title>[^"]+)" має рівень "(?P<level>[^"]+)"$'))
def line_level(world: World, title: str, level: str) -> None:
    assert _find(world, title).level == level, world.output


@then(
    parsers.re(
        r'рядок "(?P<title>[^"]+)" має рівень "(?P<level>[^"]+)" і порадою "(?P<advice>[^"]+)"$'
    )
)
def line_level_advice(world: World, title: str, level: str, advice: str) -> None:
    entry = _find(world, title)
    assert entry.level == level, world.output
    assert len(entry.advice) == 1, world.output
    assert entry.advice[0].startswith("що зробити:"), world.output
    assert advice in entry.advice[0], world.output


@then(parsers.parse('у пораді рядка "{title}" нема "{text}"'))
def advice_lacks(world: World, title: str, text: str) -> None:
    assert not any(text in line for line in _find(world, title).advice), world.output


@then(parsers.parse('у рядку "{title}" є "{text}"'))
def line_has(world: World, title: str, text: str) -> None:
    assert text in _find(world, title).text, world.output


@then(parsers.parse('рядка "{title}" нема'))
def line_missing(world: World, title: str) -> None:
    assert [e for e in _entries(world) if _title(e) == title] == [], world.output


@then(parsers.parse('є рівно один рядок "{title}"'))
def one_line(world: World, title: str) -> None:
    assert len([e for e in _entries(world) if _title(e) == title]) == 1, world.output


@then(parsers.parse('кожна перевірка має рядок "{level}"'))
def every_line_is(world: World, level: str) -> None:
    entries = _entries(world)
    assert len(entries) >= 20, world.output
    assert {entry.level for entry in entries} == {level}, world.output


@then("проблем нема")
def no_problems(world: World) -> None:
    assert [e for e in _entries(world) if e.level == "проблема"] == [], world.output


@then(parsers.parse("код виходу {code:d}"))
def exit_code(world: World, code: int) -> None:
    assert world.code == code, world.output


@then("кожен рядок «проблема» й «попередження» має рівно один рядок «що зробити»")
def advice_for_each(world: World) -> None:
    flagged = [e for e in _entries(world) if e.level != "ок"]
    assert len(flagged) >= 4, world.output
    for entry in flagged:
        assert len(entry.advice) == 1, world.output
        assert entry.advice[0].startswith("що зробити: "), world.output
        assert entry.advice[0] != "що зробити:", world.output


@then("рядки «ок» без порад")
def no_advice_for_ok(world: World) -> None:
    assert all(not e.advice for e in _entries(world) if e.level == "ок"), world.output


@then("у виводі нема жодного секрету")
def no_secrets(world: World) -> None:
    assert world.output, "вивід порожній"
    for value in _secret_values(world):
        assert value not in world.output, f"секрет у виводі: {value[:4]}…"


@then("у виводі нема адреси бази")
def no_database_url(world: World) -> None:
    assert world.env["SLATE_DATABASE_URL"] not in world.output
    assert "postgresql+psycopg" not in world.output
    assert "@127.0.0.1:5432" not in world.output


@then(parsers.parse('вивід — одне повідомлення із "{text}"'))
def single_message(world: World, text: str) -> None:
    lines = [line for line in world.output.splitlines() if line.strip()]
    assert len(lines) == 1, world.output
    assert text in lines[0], world.output


@then("у виводі нема traceback")
def no_traceback(world: World) -> None:
    assert "Traceback" not in world.output


@then("запитів до сервісів і служб не було")
def nothing_touched(world: World) -> None:
    assert world.web.requests == []
    assert world.systemctl_calls == []
    assert world.database.urls == []


@then(parsers.parse('запитів до "{fragment}" не було'))
def no_requests(world: World, fragment: str) -> None:
    assert world.web.asked(fragment) == []


@then("запитів про плагіни Jellyfin не було")
def no_plugin_requests(world: World) -> None:
    assert world.web.asked("/Plugins") == []


@then("до Telegram не надсилали getUpdates")
def no_get_updates(world: World) -> None:
    assert world.web.asked("api.telegram.org")
    assert world.web.asked("getUpdates") == []


@then("до Telegram запитів не було")
def no_telegram_requests(world: World) -> None:
    assert world.web.asked("api.telegram.org") == []


@then("doctor нічого не змінив")
def nothing_changed(world: World) -> None:
    assert world.env_path.read_bytes() == world.env_before
    assert world.systemctl_calls
    assert all(call[0] == "is-active" for call in world.systemctl_calls)
    for line in world.web.requests:
        method, _, address = line.partition(" ")
        assert method == "GET" or any(part in address for part in READING_POSTS), line
