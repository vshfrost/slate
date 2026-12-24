"""Кроки для features/board_settings.feature: налаштування з борди через HTTP; Prowlarr і qBittorrent — фейки."""

import socket
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.ports.media import IndexUnavailable
from bootstrap.api import container_of, create_app
from bootstrap.container import Container
from bootstrap.settings import Settings
from domain.search.releases import FoundRelease
from tests.support.messenger import FakeMessenger
from tests.support.torrents import FakeDownloads

scenarios("features/board_settings.feature")

PATH = "/board/settings"
ACCOUNT = "/board/account"
PROFILE_KEYS = ("download_limit_gb", "tv_dolby_vision", "tv_max_mbps")
SEARCH_KEYS = ("languages", "min_quality", "screeners")
SECRETS = {
    "prowlarr_api_key": "PROWLARR-KEY-SECRET",
    "qbit_password": "QBIT-PASSWORD-SECRET",
    "jellyfin_api_key": "JELLYFIN-KEY-SECRET",
    "jellyfin_webhook_secret": "WEBHOOK-SECRET-0123456789",
}
YES = {"так": True, "ні": False}


class FakeProwlarr:
    def __init__(self) -> None:
        self.names_known: list[str] = []
        self.down = False

    async def search(self, query: str) -> list[FoundRelease]:
        return []

    async def names(self) -> list[str]:
        if self.down:
            raise IndexUnavailable("Prowlarr не відповідає")
        return list(self.names_known)


@dataclass
class World:
    client: TestClient
    container: Container
    response: Any = None
    # Що прочитала кожна борда: її відповідь `GET /board/settings`.
    reads: dict[str, dict[str, Any]] = field(default_factory=dict)

    def body(self) -> dict[str, Any]:
        assert self.response is not None, "налаштування ще не читали"
        body: dict[str, Any] = self.response.json()
        return body


@pytest.fixture
def prowlarr() -> FakeProwlarr:
    return FakeProwlarr()


@pytest.fixture
def config() -> dict[str, Any]:
    return {}


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    config: dict[str, Any],
    prowlarr: FakeProwlarr,
) -> Iterator[World]:
    monkeypatch.setattr("bootstrap.container.ProwlarrIndex", lambda **_: prowlarr)
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
    )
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


def _stored(world: World, values: dict[str, object]) -> None:
    world.client.portal.call(world.container.settings_desk.change, values)  # type: ignore[union-attr]


def _current(world: World) -> Any:
    return world.client.portal.call(world.container.settings_desk.current)  # type: ignore[union-attr]


def _split(text: str) -> list[str]:
    return text.split()


# --- Дано ---


@given(parsers.parse("Prowlarr знає трекери {names}"))
def known_trackers(prowlarr: FakeProwlarr, names: str) -> None:
    prowlarr.names_known = [name.strip().strip('"') for name in names.split(",")]


@given("Prowlarr не відповідає")
def prowlarr_down(prowlarr: FakeProwlarr) -> None:
    prowlarr.down = True


@given(
    parsers.parse(
        'у налаштуваннях: трекер "{tracker}" вимкнено, лист перевіряється о "{wait}", серії о "{series}", пояс "{zone}", ремукс {remux}'
    )
)
def stored_settings(
    world: World, tracker: str, wait: str, series: str, zone: str, remux: str
) -> None:
    _stored(
        world,
        {
            "disabled_trackers": [tracker],
            "wait_times": wait.split(),
            "series_times": series.split(),
            "timezone": zone,
            "remux": remux == "увімкнено",
        },
    )


@given(
    parsers.parse(
        "у налаштуваннях: ліміт скачувань {gb:d} ГБ, телевізор {dv} Dolby Vision, найбільший бітрейт {mbps:d} Мбіт/с"
    )
)
def stored_profile(world: World, gb: int, dv: str, mbps: int) -> None:
    _stored(
        world,
        {
            "download_limit_gb": gb,
            "tv_dolby_vision": dv == "з",
            "tv_max_mbps": mbps,
        },
    )


@given("у налаштуваннях задано токени, ключі й паролі")
def secrets_set(config: dict[str, Any]) -> None:
    config.update({key: SecretStr(value) for key, value in SECRETS.items()})


# --- Коли ---


@when(parsers.parse('"{who}" читає налаштування'))
def read(world: World, who: str) -> None:
    world.response = world.client.get(PATH)
    if world.response.status_code == 200:
        world.reads[who] = world.body()


def _number(text: str) -> int | float | str:
    """`0`, `-5` → ціле; `2.5` → дробове; решта лишається текстом: так на сервер надходять хибні значення."""
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            continue
    return text


def _body(
    world: World, who: str, rows: list[list[str]], *, trackers: bool
) -> dict[str, Any]:
    assert who in world.reads, f"«{who}» не прочитала налаштувань"
    read_ = world.reads[who]
    shown = read_["settings"]
    body: dict[str, Any] = {"revision": read_["revision"], **shown}
    if not trackers:
        del body["disabled_trackers"]
    for key, text in rows[1:]:
        if key in ("remux", "remux_dv", "tv_dolby_vision", "screeners"):
            body[key] = YES[text]
        elif key == "languages":
            body[key] = [] if text == "немає" else text.split()
        elif key in ("download_limit_gb", "tv_max_mbps"):
            body[key] = _number(text)
        elif key in ("wait_times", "series_times", "disabled_trackers"):
            body[key] = _split(text)
        else:
            body[key] = text
    return body


@when(parsers.parse('"{who}" зберігає налаштування:'))
def save(world: World, who: str, datatable: list[list[str]]) -> None:
    world.response = world.client.put(
        PATH, json=_body(world, who, datatable, trackers=True)
    )


@when(parsers.parse('"{who}" зберігає налаштування без трекерів:'))
def save_without_trackers(world: World, who: str, datatable: list[list[str]]) -> None:
    world.response = world.client.put(
        PATH, json=_body(world, who, datatable, trackers=False)
    )


@when("борда читає кабінет")
def read_account(world: World) -> None:
    world.response = world.client.get(ACCOUNT)


# --- Тоді ---


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


def _row_matches(shown: dict[str, Any], row: list[str]) -> None:
    own = {key: shown[key] for key in shown if key not in PROFILE_KEYS + SEARCH_KEYS}
    assert own == {
        "disabled_trackers": [] if row[0] == "немає" else row[0].split(", "),
        "wait_times": row[1].split(),
        "series_times": row[2].split(),
        "timezone": row[3],
        "remux": YES[row[4]],
        "remux_dv": YES[row[5]],
    }


@then("ліміт і профіль телевізора у відповіді:")
def profile_in_response(world: World, datatable: list[list[str]]) -> None:
    row = datatable[1]
    shown = world.body()["settings"]
    assert {key: shown[key] for key in PROFILE_KEYS} == {
        "download_limit_gb": int(row[0]),
        "tv_dolby_vision": YES[row[1]],
        "tv_max_mbps": int(row[2]),
    }


@then("мови, якість і екранки у відповіді:")
def search_in_response(world: World, datatable: list[list[str]]) -> None:
    row = datatable[1]
    shown = world.body()["settings"]
    assert {key: shown.get(key) for key in SEARCH_KEYS} == {
        "languages": row[0].split(),
        "min_quality": row[1],
        "screeners": YES[row[2]],
    }


@then(parsers.parse('в базі мови "{codes}"'))
def stored_languages(world: World, codes: str) -> None:
    assert " ".join(_current(world).languages) == codes


@then(parsers.parse('в базі найнижча якість "{quality}"'))
def stored_quality(world: World, quality: str) -> None:
    assert _current(world).min_quality == quality


@then(parsers.parse("в базі екранки {state}"))
def stored_screeners(world: World, state: str) -> None:
    assert _current(world).screeners == (state == "увімкнено")


@then(parsers.parse("в базі ліміт скачувань {gb:d} ГБ"))
def stored_limit(world: World, gb: int) -> None:
    assert _current(world).download_limit_gb == gb


@then(parsers.parse("в базі Dolby Vision телевізора {state}"))
def stored_tv_dv(world: World, state: str) -> None:
    assert _current(world).tv_dolby_vision == (state == "увімкнено")


@then(parsers.parse("в базі найбільший бітрейт телевізора {mbps:d} Мбіт/с"))
def stored_tv_mbps(world: World, mbps: int) -> None:
    assert _current(world).tv_max_mbps == mbps


@then("налаштування у відповіді:")
def settings_in_response(world: World, datatable: list[list[str]]) -> None:
    _row_matches(world.body()["settings"], datatable[1])


@then("налаштування в кабінеті:")
def settings_in_account(world: World, datatable: list[list[str]]) -> None:
    assert world.response.status_code == 200, world.response.text
    _row_matches(world.body()["settings"], datatable[1])


@then(parsers.parse('трекери у відповіді: "{names}"'))
def trackers_are(world: World, names: str) -> None:
    assert world.response.status_code == 200, world.response.text
    assert world.body()["trackers"] == names.split()


@then("переліку трекерів у відповіді нема")
def trackers_unknown(world: World) -> None:
    assert world.body()["trackers"] is None


@then(parsers.parse('відмова про поле "{name}"'))
def refused_about(world: World, name: str) -> None:
    assert world.response.status_code == 422, world.response.text
    fields = [error["field"] for error in world.body()["field_errors"]]
    assert name in fields, world.body()
    assert all(error["message"].strip() for error in world.body()["field_errors"])


@then(parsers.parse('відмова про поле "{name}" з поясненням "{fragment}"'))
def refused_with_text(world: World, name: str, fragment: str) -> None:
    assert world.response.status_code == 422, world.response.text
    messages = [
        error["message"]
        for error in world.body()["field_errors"]
        if error["field"] == name
    ]
    assert any(fragment in message for message in messages), world.body()


@then(parsers.parse('відмова з кодом "{code}"'))
def refused_with_code(world: World, code: str) -> None:
    assert world.body()["code"] == code


@then(parsers.parse('в базі зона "{zone}"'))
def stored_zone(world: World, zone: str) -> None:
    assert _current(world).timezone == zone


@then(parsers.parse('в базі час перевірки серіалів "{times}"'))
def stored_series(world: World, times: str) -> None:
    assert ",".join(f"{at:%H:%M}" for at in _current(world).series_times) == times


@then(parsers.parse("в базі авторемукс {state}"))
def stored_remux(world: World, state: str) -> None:
    assert _current(world).remux == (state == "увімкнено")


@then(parsers.parse("в базі перетворення Dolby Vision {state}"))
def stored_dv(world: World, state: str) -> None:
    assert _current(world).remux_dv == (state == "увімкнено")


@then("в базі вимкнених трекерів нема")
def stored_no_trackers(world: World) -> None:
    assert _current(world).disabled_trackers == frozenset()


@then("у відповіді нема жодного з токенів, ключів і паролів")
def no_secrets(world: World) -> None:
    assert world.response.status_code == 200, world.response.text
    for secret in [
        *SECRETS.values(),
        world.container.settings.database_url.get_secret_value(),
    ]:
        assert secret not in world.response.text
