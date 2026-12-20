"""Кроки для features/setup_jellyfin_webhook.feature."""

import base64
import re
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.jellyfin_plugins import JellyfinPluginsApi
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_jellyfin import FakeJellyfinServer
from tests.support.webhook_plugin import OLD_TEMPLATE_B64

scenarios("features/setup_jellyfin_webhook.feature")

WEBHOOK_GUID = "71552a5a-5c5c-4350-a2ae-ebe451a30173"


@pytest.fixture
def jellyfin() -> FakeJellyfinServer:
    return FakeJellyfinServer()


@pytest.fixture
def generated() -> list[str]:
    """Секрети, які видасть генератор майстра, по черзі."""
    return []


def _write_env(session: Session, *lines: str) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    existing = session.env_path.read_text() if session.env_path.exists() else ""
    session.env_path.write_text(existing + "".join(f"{line}\n" for line in lines))
    session.env_path.chmod(0o600)


@given(
    parsers.parse('Jellyfin налаштований для slate з ключем API "{key}"'),
    target_fixture="api_key",
)
def configured(session: Session, jellyfin: FakeJellyfinServer, key: str) -> str:
    jellyfin.add_user("olena", "s3cret-pass")
    jellyfin.keys["slate"] = key
    _write_env(
        session,
        "SLATE_JELLYFIN_URL=http://127.0.0.1:8096",
        f"SLATE_JELLYFIN_API_KEY={key}",
    )
    return key


@given("у налаштуваннях slate ще нема ключа API Jellyfin")
def no_api_key(session: Session) -> None:
    _write_env(session, "SLATE_JELLYFIN_PORT=8096")


@given(parsers.parse('у налаштуваннях slate задано "{line}"'))
def env_line(session: Session, line: str) -> None:
    _write_env(session, line)


@given(parsers.parse('майстер генерує секрет "{secret}"'))
def one_secret(generated: list[str], secret: str) -> None:
    generated.append(secret)


@given(parsers.parse("майстер генерує секрети {values}"))
def secrets_in_row(generated: list[str], values: str) -> None:
    generated.extend(item.strip().strip('"') for item in values.split(","))


@given(parsers.parse('у Jellyfin уже стоїть плагін "{name}"'))
def installed(jellyfin: FakeJellyfinServer, name: str) -> None:
    jellyfin.add_plugin(name, WEBHOOK_GUID)


@given(parsers.parse('в каталозі Jellyfin нема плагіна "{name}"'))
def not_in_catalog(jellyfin: FakeJellyfinServer, name: str) -> None:
    del jellyfin.catalog[name]


@given(parsers.parse("Jellyfin не відповідає на перші {count:d} запитів"))
@given("Jellyfin не відповідає на перший запит")
def first_down(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.fail_next = 1


def down_for(jellyfin: FakeJellyfinServer, count: int) -> None:
    jellyfin.fail_next = count


@given(parsers.parse("після перезапуску Jellyfin {count:d} рази відповідає 503"))
def restart_503(jellyfin: FakeJellyfinServer, count: int) -> None:
    jellyfin.restart_script = [503] * count


@given("після перезапуску Jellyfin спершу відхиляє з'єднання, потім відповідає 503")
def restart_refused_then_503(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.restart_script = [None, None, 503, 503]


@given("після перезапуску Jellyfin відповідає 503 довше за ліміт спроб")
def restart_503_forever(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.restart_script = [503] * 1000


@given("після перезапуску Jellyfin відповідає 503, а потім 401")
def restart_503_then_401(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.restart_script = [503, 401]


@given(parsers.parse('на питання "{key}" відповідь повтор один раз'))
def answer_retry_once(session: Session, key: str) -> None:
    session.answers[key] = ["так"]


@given(parsers.parse('у плагіні є чужий вебхук "{name}"'))
def foreign_hook(jellyfin: FakeJellyfinServer, name: str) -> None:
    jellyfin.plugin_configs[WEBHOOK_GUID] = {
        "ServerUrl": "http://jellyfin.example",
        "GenericOptions": [{"WebhookName": name, "WebhookUri": "http://alerts.local"}],
    }


@given("у плагіні стерто всі вебхуки")
def hooks_erased(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.plugin_configs[WEBHOOK_GUID]["GenericOptions"] = []


@given(
    parsers.parse(
        'у плагіні вебхук "{name}" має чужий заголовок "{header}" зі значенням "{value}"'
    )
)
def foreign_header(
    jellyfin: FakeJellyfinServer, name: str, header: str, value: str
) -> None:
    hook = _hook(jellyfin, name)
    hook["Headers"] = [{"Key": header, "Value": value}]


@given(parsers.parse('у плагіні вебхук "{name}" має старий шаблон'))
def old_template(jellyfin: FakeJellyfinServer, name: str) -> None:
    _hook(jellyfin, name)["Template"] = OLD_TEMPLATE_B64


def _run(session: Session, jellyfin: FakeJellyfinServer, generated: list[str]) -> None:
    secrets: Iterator[str] = iter(generated)
    next_secret: Callable[[], str] = lambda: next(secrets)  # noqa: E731
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(FakeUfw()),
        jellyfin_webhook=JellyfinPluginsApi(
            urlopen=jellyfin.urlopen, attempts=1, sleep=lambda _seconds: None
        ),
        new_secret=next_secret,
    )
    try:
        Setup(steps, session.prompter(), session.settings).run("webhook")
    except SetupError as error:
        session.error = error


@given(parsers.parse('крок "webhook" уже пройдено'))
def webhook_done(
    session: Session, jellyfin: FakeJellyfinServer, generated: list[str]
) -> None:
    _run(session, jellyfin, generated)
    assert session.error is None, session.error
    session.output.clear()


@when(parsers.parse('запускають крок "webhook"'))
@when(parsers.parse('запускають крок "webhook" ще раз'))
def run_webhook(
    session: Session, jellyfin: FakeJellyfinServer, generated: list[str]
) -> None:
    if not generated:
        generated.append("generated-secret-default-1")
    _run(session, jellyfin, generated)


def _options(jellyfin: FakeJellyfinServer) -> list[dict[str, Any]]:
    config = jellyfin.plugin_configs.get(WEBHOOK_GUID, {})
    return list(config.get("GenericOptions", []))


def _hooks(jellyfin: FakeJellyfinServer, name: str) -> list[dict[str, Any]]:
    return [hook for hook in _options(jellyfin) if hook.get("WebhookName") == name]


def _hook(jellyfin: FakeJellyfinServer, name: str) -> dict[str, Any]:
    found = _hooks(jellyfin, name)
    assert len(found) == 1, f"вебхуків {name!r}: {len(found)}"
    return found[0]


@then(
    parsers.parse('Jellyfin отримав запит на встановлення плагіна "{name}" з каталогу')
)
def install_requested(
    session: Session, jellyfin: FakeJellyfinServer, name: str
) -> None:
    assert session.error is None, session.error
    assert jellyfin.install_requests == [{"name": name, "guid": WEBHOOK_GUID}]


@then("Jellyfin не отримував запитів на встановлення плагінів")
def no_install(session: Session, jellyfin: FakeJellyfinServer) -> None:
    assert session.error is None, session.error
    assert jellyfin.install_requests == []


@then(parsers.parse("Jellyfin перезапускався {count:d} раз"))
def restarted(jellyfin: FakeJellyfinServer, count: int) -> None:
    assert jellyfin.restarts == count


@then(parsers.parse('плагін "{name}" у Jellyfin активний'))
def plugin_active(session: Session, jellyfin: FakeJellyfinServer, name: str) -> None:
    assert session.error is None, session.error
    assert [plugin["Name"] for plugin in jellyfin.plugins.values()] == [name]


@then(parsers.parse("Jellyfin записував налаштування плагіна {count:d} раз"))
def writes(jellyfin: FakeJellyfinServer, count: int) -> None:
    assert jellyfin.configuration_writes == count


@then(parsers.parse('плагін надсилає вебхук "{name}"'))
def has_hook(session: Session, jellyfin: FakeJellyfinServer, name: str) -> None:
    assert session.error is None, session.error
    _hook(jellyfin, name)


@then(parsers.parse('у плагіні рівно 1 вебхук "{name}"'))
def one_hook(session: Session, jellyfin: FakeJellyfinServer, name: str) -> None:
    assert session.error is None, session.error
    assert len(_hooks(jellyfin, name)) == 1


@then(parsers.parse('у плагіні є чужий вебхук "{name}"'))
def foreign_kept(jellyfin: FakeJellyfinServer, name: str) -> None:
    assert [hook["WebhookUri"] for hook in _hooks(jellyfin, name)] == [
        "http://alerts.local"
    ]


@then(parsers.parse('вебхук "{name}" плагіна веде на "{uri}"'))
def hook_uri(
    session: Session, jellyfin: FakeJellyfinServer, name: str, uri: str
) -> None:
    assert session.error is None, session.error
    assert _hook(jellyfin, name)["WebhookUri"] == uri


@then(parsers.parse('вебхук "{name}" слухає лише подію "{event}"'))
def hook_event(jellyfin: FakeJellyfinServer, name: str, event: str) -> None:
    assert _hook(jellyfin, name)["NotificationTypes"] == [event]


@then(parsers.parse('вебхук "{name}" охоплює фільми й серії'))
def hook_items(jellyfin: FakeJellyfinServer, name: str) -> None:
    hook = _hook(jellyfin, name)
    assert hook["EnableMovies"] is True
    assert hook["EnableEpisodes"] is True


@then(parsers.parse('шаблон вебхука "{name}" містить поля "{fields}"'))
def hook_template(
    session: Session, jellyfin: FakeJellyfinServer, name: str, fields: str
) -> None:
    assert session.error is None, session.error
    template = base64.b64decode(_hook(jellyfin, name)["Template"]).decode()
    for field in fields.split(", "):
        pattern = f'"{field}": "' + r"\{{2,3}" + field + r"\}{2,3}" + '"'
        assert re.search(pattern, template)


@then(
    parsers.parse(
        'шаблон вебхука "{name}" бере "{first}" і "{second}" у потрійних дужках'
    )
)
def hook_template_triple(
    session: Session, jellyfin: FakeJellyfinServer, name: str, first: str, second: str
) -> None:
    assert session.error is None, session.error
    template = base64.b64decode(_hook(jellyfin, name)["Template"]).decode()
    for field in (first, second):
        assert f'"{field}": "{{{{{{{field}}}}}}}"' in template


@then(
    parsers.parse(
        'вебхук "{name}" надсилає заголовок "{header}" зі значенням "{value}"'
    )
)
def hook_header(
    session: Session, jellyfin: FakeJellyfinServer, name: str, header: str, value: str
) -> None:
    assert session.error is None, session.error
    assert _hook(jellyfin, name)["Headers"] == [{"Key": header, "Value": value}]


@then(parsers.parse("майстер зупинився з поясненням, що Jellyfin не відповідає"))
def stopped_unavailable(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "Jellyfin не відповідає" in str(session.error)


@then("майстер зупинився з поясненням, що Jellyfin ще не запустився")
def stopped_not_started(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "Jellyfin ще не запустився" in str(session.error)


@then("майстер зупинився одразу з відмовою Jellyfin HTTP 401")
def stopped_401(session: Session, jellyfin: FakeJellyfinServer) -> None:
    assert isinstance(session.error, SetupError)
    assert "HTTP 401" in str(session.error)
    assert "ще не запустився" not in str(session.error)
    assert jellyfin.restart_script == []


@then("майстер не пропонував спробувати ще раз")
def no_retry_offer(session: Session) -> None:
    assert "retry:webhook" not in session.asked


@then("майстер пропонував спробувати ще раз")
def retry_offered(session: Session) -> None:
    assert "retry:webhook" in session.asked


@then("майстер зупинився з поясненням, що плагін Webhook не вдалося поставити")
def stopped_install(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "Webhook" in str(session.error)
    assert "не вдалося поставити" in str(session.error)


@then(parsers.parse('майстер зупинився з порадою спершу пройти крок "{step}"'))
def stopped_advice(session: Session, step: str) -> None:
    assert isinstance(session.error, SetupError)
    assert f"slate setup {step}" in str(session.error)
