"""Кроки для features/prowlarr_command.feature і prowlarr_errors.feature."""

import logging
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import FirewallRule
from bootstrap.cli import main
from infrastructure.setup.env_file import EnvFile
from infrastructure.setup.prowlarr import ProwlarrSetup
from tests.support.prowlarr import schema
from tests.support.prowlarr_host import API_KEY, write_config
from tests.support.prowlarr_world import LOGIN, World

scenarios("features/prowlarr_command.feature")
scenarios("features/prowlarr_errors.feature")

PORT = 9696


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(root=tmp_path)


@given(
    parsers.parse(
        'slate налаштований: IP сервера "{ip}", мережа "{cidr}", пароль Prowlarr "{password}"'
    )
)
def configured(world: World, ip: str, cidr: str, password: str) -> None:
    world.env_path.write_text(
        f"SLATE_LAN_IP={ip}\nSLATE_LAN_CIDR={cidr}\n"
        f"SLATE_PROWLARR_URL=http://127.0.0.1:9696\n"
        f"SLATE_PROWLARR_API_KEY={API_KEY}\n"
        f"SLATE_PROWLARR_USER={LOGIN}\nSLATE_PROWLARR_PASSWORD={password}\n"
    )
    world.env_path.chmod(0o600)
    world.api.set_own_login(LOGIN, password)


@given("slate ще не налаштований")
def not_configured(world: World) -> None:
    world.env_path.unlink(missing_ok=True)


@given("slate не знає пароля Prowlarr")
def password_unknown(world: World) -> None:
    lines = [
        line
        for line in world.env_path.read_text().splitlines()
        if not line.startswith(("SLATE_PROWLARR_USER", "SLATE_PROWLARR_PASSWORD"))
    ]
    world.env_path.write_text("\n".join(lines) + "\n")


@given("Prowlarr закритий і працює")
def closed_and_running(world: World) -> None:
    write_config(world.config_path, bind="127.0.0.1")
    world.api.listening = "127.0.0.1"


@given(parsers.parse('у Prowlarr додано індексатор "{name}"'))
def indexer_added(world: World, name: str) -> None:
    world.api.schemas.append(schema(name))
    world.api.indexers.append({"id": 1, "name": name, "definitionName": name.lower()})


@given("Prowlarr після перезапуску не піднімається")
def wont_start(world: World) -> None:
    world.service.fails = True


@given("команду запускає не root")
def not_root(world: World) -> None:
    world.root_user = False


@when(parsers.parse('запускають "{command}"'))
@when(parsers.parse('запускають "{command}" ще раз'))
def run_command(world: World, command: str) -> None:
    world.run(command)


@when(
    parsers.parse('запускають справжню команду "{command}" без файлу налаштувань'),
    target_fixture="real",
)
def run_real(
    command: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> tuple[int, str]:
    with pytest.raises(SystemExit) as stopped:
        main([*command.split()[1:], "--env-file", str(tmp_path / "nothing.env")])
    return int(str(stopped.value.code)), capsys.readouterr().err


@then("команда завершилась успішно")
def succeeded(world: World) -> None:
    assert world.results[-1].ok, world.results[-1].text


@then("команда завершилась помилкою")
def failed(world: World) -> None:
    assert not world.results[-1].ok, world.results[-1].text


@then(parsers.parse('у виводі команди є "{text}"'))
def output_has(world: World, text: str) -> None:
    assert text in world.results[-1].text


@then(parsers.parse('у виводі команди немає "{text}"'))
def output_lacks(world: World, text: str) -> None:
    assert text not in world.results[-1].text


@then("обидва виводи однакові")
def same_outputs(world: World) -> None:
    assert len(world.results) == 2
    assert world.results[0].text == world.results[1].text


@then(parsers.parse('ufw дозволяє порт {port:d} з "{source}"'))
def ufw_allows(world: World, port: int, source: str) -> None:
    assert FirewallRule(source, port) in world.ufw.rules


@then(parsers.parse("у ufw рівно одне правило для порту {port:d}"))
def one_rule(world: World, port: int) -> None:
    assert len([r for r in world.ufw.rules if r.port == port]) == 1


@then(parsers.parse("у ufw нема правил для порту {port:d}"))
def no_rules(world: World, port: int) -> None:
    assert [r for r in world.ufw.rules if r.port == port] == []


@then("Prowlarr слухає на всіх адресах")
def listens_all(world: World) -> None:
    assert world.api.listening == "*"


@then(parsers.parse('Prowlarr слухає лише "{address}"'))
def listens_only(world: World, address: str) -> None:
    assert world.api.listening == address


@then("Prowlarr перезапущено один раз")
def restarted_once(world: World) -> None:
    assert world.service.restarts == 1


@then("Prowlarr не перезапускали")
def not_restarted(world: World) -> None:
    assert world.service.restarts == 0


@then(parsers.parse('у Prowlarr лишився індексатор "{name}"'))
def indexer_kept(world: World, name: str) -> None:
    assert [i["name"] for i in world.api.indexers] == [name]


@then(parsers.parse('slate за ключем зі файлу налаштувань бачить індексатор "{name}"'))
def slate_sees_indexer(world: World, name: str) -> None:
    values = EnvFile(world.env_path).read()
    server = ProwlarrSetup(world.config_path, urlopen=world.api.urlopen).connect(
        values["SLATE_PROWLARR_URL"], values["SLATE_PROWLARR_API_KEY"]
    )
    assert world.api.listening == "127.0.0.1"
    assert [o.name for o in server.public_indexers()] == [name]


@then("вивід команди — один рядок із порадою запускати від root")
def one_line_root(world: World) -> None:
    text = world.results[-1].text
    assert "\n" not in text.strip()
    assert "root" in text
    assert "Traceback" not in text


@then("вивід команди — один рядок із порадою slate setup")
def one_line_setup(world: World) -> None:
    text = world.results[-1].text
    assert "\n" not in text.strip()
    assert "slate setup" in text
    assert "Traceback" not in text


@then("пароль є лише у виводі першого запуску")
def password_only_first(world: World) -> None:
    assert "pw-secret-12345" in world.results[0].text
    assert "pw-secret-12345" not in world.results[1].text


@then("пароль не потрапив у команди ufw і systemctl")
def password_not_in_commands(world: World) -> None:
    commands = [*world.ufw.commands, *world.service.calls]
    assert commands
    assert not any("pw-secret-12345" in " ".join(c) for c in commands)


@then("пароль не потрапив у журнали")
def password_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    assert "pw-secret-12345" not in caplog.text


@then("код виходу 1")
def exit_one(real: tuple[int, str]) -> None:
    assert real[0] == 1


@then("в stderr один рядок без traceback")
def one_stderr_line(real: tuple[int, str]) -> None:
    assert len(real[1].strip().splitlines()) == 1
    assert "Traceback" not in real[1]
