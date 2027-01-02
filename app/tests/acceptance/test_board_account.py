"""Кроки для features/board_account.feature: кабінет борди через HTTP, зовнішні сервіси — фейки."""

import socket
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.ports.account import Reach
from bootstrap.api import container_of, create_app
from bootstrap.container import Container
from bootstrap.settings import Settings
from tests.support.bot_api import FakeBotApi
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger
from tests.support.services import FakeServices
from tests.support.torrents import FakeDownloads, info_hash_of

scenarios("features/board_account.feature")

GB = 1024**3
PATH = "/board/account"
TELEGRAM_TOKEN = "123456:TELEGRAM-TOKEN-SECRET"  # noqa: S105 (тестовий, не секрет)
SECRETS = {
    "prowlarr_api_key": "PROWLARR-KEY-SECRET",
    "qbit_password": "QBIT-PASSWORD-SECRET",
    "jellyfin_api_key": "JELLYFIN-KEY-SECRET",
    "jellyfin_webhook_secret": "WEBHOOK-SECRET-0123456789",
}


@dataclass
class World:
    client: TestClient
    container: Container
    response: Any = None

    def body(self) -> dict[str, Any]:
        assert self.response is not None, "кабінет ще не читали"
        assert self.response.status_code == 200, self.response.text
        body: dict[str, Any] = self.response.json()
        return body


@pytest.fixture
def config() -> dict[str, Any]:
    """Налаштування slate для сценарію; кроки «Дано» доповнюють їх до того, як збереться застосунок."""
    return {}


@pytest.fixture
def downloads() -> FakeDownloads:
    return FakeDownloads()


@pytest.fixture
def services() -> FakeServices:
    return FakeServices()


@pytest.fixture
def bot_api(monkeypatch: pytest.MonkeyPatch) -> FakeBotApi:
    api = FakeBotApi(TELEGRAM_TOKEN)
    monkeypatch.setattr(urllib.request, "urlopen", api.urlopen)
    return api


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    config: dict[str, Any],
    downloads: FakeDownloads,
    bot_api: FakeBotApi,
    services: FakeServices,
    clock: FakeClock,
) -> Iterator[World]:
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: downloads
    )
    monkeypatch.setattr(
        "bootstrap.container.HttpServiceProbe", services.probe, raising=False
    )
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    monkeypatch.setattr(
        "bootstrap.container.build_messenger", lambda *_: FakeMessenger()
    )
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
        **config,
    )
    app = create_app(settings)
    with TestClient(app, base_url="http://192.168.1.20:8000") as client:
        yield World(client, container_of(app))


def _change_settings(world: World, values: dict[str, object]) -> None:
    world.client.portal.call(world.container.settings_desk.change, values)  # type: ignore[union-attr]


# --- Дано ---


@given(parsers.parse('slate версії "{version}"'))
def version(config: dict[str, Any], version: str) -> None:
    config["version"] = version


@given(parsers.parse("межа скачувань {gb:d} ГБ"))
def limit(world: World, gb: int) -> None:
    _change_settings(world, {"download_limit_gb": gb})


@given(parsers.parse("вільно на диску {gb:d} ГБ"))
def free_space(downloads: FakeDownloads, gb: int) -> None:
    downloads.free = gb * GB


@given("вільне місце на диску невідоме")
def free_unknown(downloads: FakeDownloads) -> None:
    downloads.free = None


@given(
    parsers.parse(
        "у qBittorrent скачування slate: {first:d} ГБ і {second:d} ГБ, чуже скачування: {other:d} ГБ"
    )
)
def torrents(downloads: FakeDownloads, first: int, second: int, other: int) -> None:
    downloads.put(info_hash_of("a"), category="slate", size=first * GB, progress=1.0)
    downloads.put(info_hash_of("b"), category="slate", size=second * GB, progress=1.0)
    if other:
        downloads.put(
            info_hash_of("c"), category="films", size=other * GB, progress=1.0
        )


@given(
    parsers.parse(
        "у qBittorrent скачування slate на {size:d} ГБ, з яких ще докачується {left:d} ГБ"
    )
)
def active_torrent(downloads: FakeDownloads, size: int, left: int) -> None:
    key = info_hash_of("a")
    downloads.put(key, category="slate", size=size * GB, finished=False)
    downloads.items[key] = replace(downloads.items[key], amount_left=left * GB)


@given("qBittorrent не відповідає")
def qbittorrent_down(downloads: FakeDownloads) -> None:
    downloads.down = True


@given(
    parsers.parse(
        'Telegram підключено: група "{group}", бот "{name}" з іменем "{username}"'
    )
)
def telegram_on(
    config: dict[str, Any], bot_api: FakeBotApi, group: str, name: str, username: str
) -> None:
    config.update(
        chat_channel="telegram",
        telegram_bot_token=SecretStr(TELEGRAM_TOKEN),
        telegram_chat_id="-1001234",
    )
    bot = {"id": 1, "is_bot": True, "first_name": name, "username": username}
    chat = {"id": -1001234, "type": "supergroup", "title": group}
    bot_api.answer("getMe", (200, {"ok": True, "result": bot}))
    bot_api.answer("getChat", (200, {"ok": True, "result": chat}))


@given("Telegram підключено, але Bot API не відповідає")
def telegram_down(config: dict[str, Any], bot_api: FakeBotApi) -> None:
    config.update(
        chat_channel="telegram",
        telegram_bot_token=SecretStr(TELEGRAM_TOKEN),
        telegram_chat_id="-1001234",
    )
    for method in ("getMe", "getChat"):
        bot_api.answer(method, urllib.error.URLError("refused"))


@given(
    parsers.parse(
        'у налаштуваннях: трекер "{tracker}" вимкнено, лист перевіряється о "{wait}", серії о "{series}", пояс "{zone}", ремукс вимкнено'
    )
)
def stored_settings(
    world: World, tracker: str, wait: str, series: str, zone: str
) -> None:
    _change_settings(
        world,
        {
            "disabled_trackers": [tracker],
            "wait_times": wait.split(),
            "series_times": series.split(),
            "timezone": zone,
            "remux": False,
        },
    )


@given("у налаштуваннях ввімкнено перетворення Dolby Vision")
def dolby_vision_on(world: World) -> None:
    _change_settings(world, {"remux_dv": True})


@given("у налаштуваннях задано токени, ключі й паролі")
def secrets_set(config: dict[str, Any]) -> None:
    config.update({key: SecretStr(value) for key, value in SECRETS.items()})


# --- Коли ---


@when("борда читає кабінет")
def read(world: World) -> None:
    world.response = world.client.get(PATH)


@when(parsers.parse('борда читає кабінет з адресою "{host}"'))
def read_at(world: World, host: str) -> None:
    world.response = world.client.get(PATH, headers={"Host": host})


# --- Тоді ---


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


@then(parsers.parse('версія в кабінеті "{expected}"'))
def version_is(world: World, expected: str) -> None:
    assert world.body()["version"] == expected


def _service(world: World, name: str) -> dict[str, Any]:
    found = [s for s in world.body()["services"] if s["name"] == name]
    assert len(found) == 1, world.body()["services"]
    service: dict[str, Any] = found[0]
    return service


@then(parsers.parse('в кабінеті є посилання "{name}" на "{url}" з описом'))
def link_is(world: World, name: str, url: str) -> None:
    service = _service(world, name)
    assert service["url"] == url
    assert service["description"].strip()


@then("серед посилань нема борди")
def no_board_link(world: World) -> None:
    names = {s["name"] for s in world.body()["services"]}
    assert names == {"Jellyfin", "TorrServer"}
    assert all(not s["url"].endswith(":8000") for s in world.body()["services"])


@then(parsers.parse('у відповіді нема "{text}"'))
def text_absent(world: World, text: str) -> None:
    world.body()
    assert text not in world.response.text


@then("у відповіді нема жодного з токенів, ключів і паролів")
def no_secrets(world: World) -> None:
    world.body()
    secrets = [
        *SECRETS.values(),
        TELEGRAM_TOKEN,
        world.container.settings.database_url.get_secret_value(),
    ]
    for secret in secrets:
        assert secret not in world.response.text


@then(parsers.parse("slate зайняв {used:d} ГБ з межі {limit:d} ГБ"))
def used_is(world: World, used: int, limit: int) -> None:
    disk = world.body()["disk"]
    assert (disk["used_bytes"], disk["limit_bytes"]) == (used * GB, limit * GB)


@then(parsers.parse("можна скачати ще {gb:d} ГБ"))
def available_is(world: World, gb: int) -> None:
    assert world.body()["disk"]["available_bytes"] == gb * GB


@then("місця в кабінеті нема")
def no_disk(world: World) -> None:
    assert world.body()["disk"] is None


@then(parsers.parse('збій названо: "{service}"'))
def failure_named(world: World, service: str) -> None:
    problems = world.body()["problems"]
    assert [p["service"] for p in problems] == [service], problems
    assert problems[0]["text"].strip()


@then("версія й посилання на сервіси на місці")
def rest_present(world: World) -> None:
    body = world.body()
    assert body["version"]
    assert {s["name"] for s in body["services"]} == {"Jellyfin", "TorrServer"}


@then(
    parsers.parse(
        'Telegram підключено: група "{group}", бот "{name}", ім\'я "{username}"'
    )
)
def telegram_is(world: World, group: str, name: str, username: str) -> None:
    assert world.body()["telegram"] == {
        "connected": True,
        "group": group,
        "bot": {"name": name, "username": username},
        "command": None,
    }
    assert world.body()["problems"] == []


@then(parsers.parse('Telegram не підключено, підключити командою "{command}"'))
def telegram_off(world: World, command: str) -> None:
    assert world.body()["telegram"] == {
        "connected": False,
        "group": None,
        "bot": None,
        "command": command,
    }


@then("Telegram підключено без назв")
def telegram_without_names(world: World) -> None:
    telegram = world.body()["telegram"]
    assert telegram["connected"] is True
    assert (telegram["group"], telegram["bot"]) == (None, None)


@then("налаштування в кабінеті:")
def settings_are(world: World, datatable: list[list[str]]) -> None:
    _, row = datatable
    shown = world.body()["settings"]
    yes = {"так": True, "ні": False}
    # Ліміт місця й профіль телевізора теж у відповіді (їх перевіряє board_settings.feature).
    assert {"download_limit_gb", "tv_dolby_vision", "tv_max_mbps"} <= shown.keys()
    assert {
        key: shown[key]
        for key in (
            "disabled_trackers",
            "wait_times",
            "series_times",
            "timezone",
            "remux",
            "remux_dv",
        )
    } == {
        "disabled_trackers": [] if row[0] == "немає" else row[0].split(", "),
        "wait_times": row[1].split(),
        "series_times": row[2].split(),
        "timezone": row[3],
        "remux": yes[row[4]],
        "remux_dv": yes[row[5]],
    }


# --- Розклад: наступна перевірка ---

ZONES = {"Києвом": "Europe/Kyiv", "UTC": "UTC"}
KEYS = {
    "jellyfin_api_key": "JELLYFIN-KEY",
    "prowlarr_api_key": "PROWLARR-KEY",
    "qbit_password": "QBIT-PASSWORD",
}
NAMES = ("Jellyfin", "TorrServer", "Prowlarr", "qBittorrent", "Telegram")
IDS = {
    "Jellyfin": "jellyfin",
    "TorrServer": "torrserver",
    "Prowlarr": "prowlarr",
    "qBittorrent": "qbittorrent",
}
LABELS = {
    "працює": "ok",
    "не відповідає": "down",
    "не налаштовано": "not_configured",
    "потрібен вхід": "login_required",
}


@given(
    parsers.re(r"зараз (?P<moment>\d{4}-\d\d-\d\d \d\d:\d\d) за (?P<zone>Києвом|UTC)")
)
def now_is(clock: FakeClock, moment: str, zone: str) -> None:
    at = datetime.strptime(moment, "%Y-%m-%d %H:%M").replace(
        tzinfo=ZoneInfo(ZONES[zone])
    )
    clock.advance(at - clock.now())


@given(
    parsers.parse('у налаштуваннях: лист перевіряється о "{wait}", серії о "{series}"')
)
def stored_times(world: World, wait: str, series: str) -> None:
    _change_settings(
        world, {"wait_times": wait.split(), "series_times": series.split()}
    )


@given(parsers.parse('у налаштуваннях пояс "{zone}"'))
def stored_zone(world: World, zone: str) -> None:
    _change_settings(world, {"timezone": zone})


def _next_check(world: World, key: str) -> str:
    checks = world.body().get("next_checks")
    assert checks is not None, "у кабінеті нема next_checks"
    shown: str = checks[key]
    return shown


@then(parsers.parse('наступна перевірка листа "{moment}"'))
def next_wait(world: World, moment: str) -> None:
    assert _next_check(world, "waitlist") == moment


@then(parsers.parse('наступна перевірка серій "{moment}"'))
def next_series(world: World, moment: str) -> None:
    assert _next_check(world, "series") == moment


# --- Стани сервісів ---


@given("усі сервіси налаштовано")
def all_configured(config: dict[str, Any], bot_api: FakeBotApi) -> None:
    config.update({key: SecretStr(value) for key, value in KEYS.items()})
    telegram_on(config, bot_api, "Кіно на двох", "Кадрик", "kadr_bot")


@given(parsers.parse('"{name}" не відповідає'))
def service_down(services: FakeServices, downloads: FakeDownloads, name: str) -> None:
    services.state[IDS[name]] = Reach.DOWN
    if name == "qBittorrent":
        downloads.down = True


@given(parsers.parse('"{name}" не приймає ключ'))
def service_login(services: FakeServices, name: str) -> None:
    services.state[IDS[name]] = Reach.LOGIN


@given(parsers.parse('проба "{name}" падає з помилкою'))
def probe_crashes(services: FakeServices, name: str) -> None:
    services.state[IDS[name]] = RuntimeError("проба впала")


def _status(world: World, name: str) -> dict[str, Any]:
    statuses = world.body().get("statuses")
    assert statuses is not None, "у кабінеті нема statuses"
    assert [s["name"] for s in statuses] == list(NAMES), statuses
    found: dict[str, Any] = next(s for s in statuses if s["name"] == name)
    return found


@then("стани сервісів:")
def statuses_are(world: World, datatable: list[list[str]]) -> None:
    for name, label in datatable[1:]:
        status = _status(world, name)
        assert (status["state"], status["label"]) == (LABELS[label], label)


@then("порад у станах нема")
def no_advice(world: World) -> None:
    assert all(_status(world, name)["advice"] is None for name in NAMES)


@then(parsers.re(r'стан сервісу "?(?P<name>\w+)"? — «(?P<label>[^»]+)» з порадою'))
def status_with_advice(world: World, name: str, label: str) -> None:
    status = _status(world, name)
    assert (status["state"], status["label"]) == (LABELS[label], label)
    assert status["advice"] is not None
    assert status["advice"].strip()


@then(parsers.re(r'стан сервісу "?(?P<name>\w+)"? — «працює» без поради'))
def status_ok(world: World, name: str) -> None:
    status = _status(world, name)
    assert (status["state"], status["label"]) == ("ok", "працює")
    assert status["advice"] is None
