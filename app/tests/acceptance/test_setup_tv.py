"""Кроки для features/setup_tv_jellyfin.feature, setup_tv_summary.feature, setup_tv_command.feature, setup_lid.feature."""

import re
from collections.abc import Mapping
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import LanAddress
from application.setup.tv import ShowTv
from application.setup.wizard import SetupError
from infrastructure.setup.jellyfin import JellyfinApi
from infrastructure.setup.pin import random_pin
from infrastructure.setup.power import LocalPower
from tests.support.setup import FakeNetwork, Session
from tests.support.setup_jellyfin import FakeJellyfinServer
from tests.support.setup_tv import TvPass, sequence

scenarios(
    "features/setup_tv_jellyfin.feature",
    "features/setup_tv_summary.feature",
    "features/setup_tv_command.feature",
    "features/setup_lid.feature",
)

LOGIND_FILE = "slate-lid.conf"


class LidWorld:
    """Кришка ноутбука на диску: каталоги ACPI й пристроїв введення, файл logind, виклики перечитування."""

    def __init__(self, root: Path) -> None:
        self.conf_dir = root / "logind.conf.d"
        self.acpi = root / "acpi-lid"
        self.inputs = root / "input"
        self.reloads = 0

    def reload(self) -> None:
        self.reloads += 1

    def power(self) -> LocalPower:
        return LocalPower(
            conf_dir=self.conf_dir,
            acpi_lid=self.acpi,
            input_class=self.inputs,
            reload=self.reload,
        )

    @property
    def conf(self) -> Path:
        return self.conf_dir / LOGIND_FILE


class UnreadableSettings:
    """Файл налаштувань, який не root прочитати не може (права 0600)."""

    def read(self) -> Mapping[str, str]:
        raise PermissionError("slate.env")

    def update(self, values: Mapping[str, str]) -> None:
        raise AssertionError("slate tv нічого не пише у файл налаштувань")


@pytest.fixture
def lid(tmp_path: Path) -> LidWorld:
    return LidWorld(tmp_path)


@pytest.fixture
def tv_pass(tmp_path: Path, lid: LidWorld) -> TvPass:
    return TvPass(tmp_path, power=lid.power())


@pytest.fixture
def jellyfin(tv_pass: TvPass) -> FakeJellyfinServer:
    return tv_pass.jellyfin


class Command:
    """Налаштування для `slate tv`: яке зараз у сервера IP і який файл налаштувань."""

    def __init__(self) -> None:
        self.address = "192.168.1.20"
        self.settings: object | None = None


@pytest.fixture
def command() -> Command:
    return Command()


# --- Дано ---------------------------------------------------------------------------------------


@given("Jellyfin ще не налаштований")
def fresh(jellyfin: FakeJellyfinServer) -> None:
    assert not jellyfin.completed


@given(
    parsers.parse('Jellyfin уже налаштований: адмін "{admin}" з паролем "{password}"')
)
def already_configured(jellyfin: FakeJellyfinServer, admin: str, password: str) -> None:
    jellyfin.add_user(admin, password)


@given(parsers.parse('у Jellyfin є користувач "{name}" з паролем "{password}"'))
def plain_user(jellyfin: FakeJellyfinServer, name: str, password: str) -> None:
    jellyfin.add_plain_user(name, password)


@given(parsers.parse('у Jellyfin нема користувача "{name}"'))
def no_user(jellyfin: FakeJellyfinServer, name: str) -> None:
    jellyfin.users.pop(name)


@given("Jellyfin недоступний")
def unavailable(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.down = True


@given("Jellyfin не створює бібліотек")
def no_libraries(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.fail_library_creation = True


@given("Jellyfin міняє пароль за старим маршрутом")
def old_route(jellyfin: FakeJellyfinServer) -> None:
    jellyfin.legacy_password_route = True


@given(
    parsers.parse(
        'майстер вигадує пароль адміна "{admin}" і пароль tv "{pin}"',
    )
)
def generated(tv_pass: TvPass, admin: str, pin: str) -> None:
    tv_pass.admin_passwords = [admin]
    tv_pass.pins = [pin]


@given(parsers.parse('служба "{unit}" не запускається'))
def unit_fails(tv_pass: TvPass, unit: str) -> None:
    tv_pass.launcher.failing[unit] = "exit-code"


@given(
    parsers.parse(
        'slate налаштований: Jellyfin з ключем API, користувачем "{name}" і паролем "{password}"'
    )
)
def configured(
    session: Session, jellyfin: FakeJellyfinServer, name: str, password: str
) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(
        "SLATE_LAN_IP=192.168.1.20\nSLATE_JELLYFIN_PORT=8096\n"
        "SLATE_JELLYFIN_URL=http://127.0.0.1:8096\nSLATE_JELLYFIN_API_KEY=slate-key\n"
    )
    session.env_path.chmod(0o600)
    jellyfin.add_user("olena", "s3cret-pass")
    jellyfin.keys["slate"] = "slate-key"
    jellyfin.add_plain_user(name, password)


@given(parsers.parse('людина відповідає на питання "{key}" просто Enter'))
def answers_enter(session: Session, key: str) -> None:
    assert key not in session.answers  # без відповіді Enter дає типове значення


@given(parsers.parse('сервер зараз має адресу "{address}"'))
def current_address(command: Command, address: str) -> None:
    command.address = address


@given(parsers.parse('борда slate слухає на порту "{port}"'))
def board_port(session: Session, port: str) -> None:
    with session.env_path.open("a") as env:
        env.write(f"SLATE_API_PORT={port}\n")


@given("файл налаштувань недоступний для читання")
def unreadable(command: Command) -> None:
    command.settings = UnreadableSettings()


@given("файл налаштувань порожній")
def empty_settings(session: Session) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text("")


@given("комп'ютер — ноутбук із кришкою")
def laptop(lid: LidWorld) -> None:
    (lid.acpi / "LID0").mkdir(parents=True)
    (lid.acpi / "LID0" / "state").write_text("state:      open\n")


@given("комп'ютер без кришки")
def no_lid(lid: LidWorld) -> None:
    assert not lid.acpi.exists()


@given(
    parsers.parse(
        'комп\'ютер, де кришка видна лише як пристрій введення "{name}"',
    )
)
def lid_as_input(lid: LidWorld, name: str) -> None:
    (lid.inputs / "input3").mkdir(parents=True)
    (lid.inputs / "input3" / "name").write_text(f"{name}\n")
    (lid.inputs / "input0").mkdir()
    (lid.inputs / "input0" / "name").write_text("AT Translated Set 2 keyboard\n")


# --- Коли ---------------------------------------------------------------------------------------


@when("запускають загальний прохід майстра")
@when("запускають загальний прохід майстра ще раз")
def run_all(session: Session, tv_pass: TvPass) -> None:
    session.error = None
    tv_pass.run(session)


@when(parsers.parse('запускають крок "{name}"'))
def run_step(session: Session, tv_pass: TvPass, name: str) -> None:
    tv_pass.run(session, name)


@when("виконують slate tv")
def run_tv(
    session: Session,
    jellyfin: FakeJellyfinServer,
    tv_pass: TvPass,
    command: Command,
) -> None:
    show = ShowTv(
        command.settings or session.settings,  # type: ignore[arg-type]
        FakeNetwork([LanAddress(command.address, 24, False)]),
        JellyfinApi(urlopen=jellyfin.urlopen),
        session.prompter(),
        sequence(tv_pass.pins),
    )
    try:
        show.execute()
    except SetupError as error:
        session.error = error


# --- Тоді: Jellyfin -----------------------------------------------------------------------------


@then(
    parsers.parse(
        'Jellyfin пройшов стартовий майстер з адміном "{admin}" і паролем "{password}"'
    )
)
def startup_done(
    session: Session, jellyfin: FakeJellyfinServer, admin: str, password: str
) -> None:
    assert session.error is None, session.error
    assert jellyfin.startup["admin"] == admin
    assert jellyfin.password_sent_on_create == password


@then("майстер зупинився зі збоєм Jellyfin")
def stopped_on_jellyfin(session: Session) -> None:
    assert isinstance(session.error, SetupError)


@then(parsers.parse('після збою у файлі налаштувань "{key}" дорівнює "{value}"'))
def env_equals_after_failure(session: Session, key: str, value: str) -> None:
    assert session.settings.read().get(key) == value


@then(parsers.parse('Jellyfin налаштований з мовою "{language}" і країною "{country}"'))
def startup_locale(jellyfin: FakeJellyfinServer, language: str, country: str) -> None:
    configuration = jellyfin.startup["configuration"]
    assert configuration["UICulture"] == language
    assert configuration["PreferredMetadataLanguage"] == language
    assert configuration["MetadataCountryCode"] == country


def _jellyfin_questions(session: Session) -> list[str]:
    """Питання кроку Jellyfin: проход завжди питає ще про Dolby Vision (крок `params`), це не про Jellyfin."""
    return [key for key in session.asked if key != "SLATE_TV_DOLBY_VISION"]


@then("майстер нічого не питав")
def asked_nothing(session: Session) -> None:
    assert session.error is None, session.error
    assert _jellyfin_questions(session) == []


@then(parsers.parse("майстер питав лише {keys}"))
def asked_only(session: Session, keys: str) -> None:
    assert session.error is None, session.error
    assert _jellyfin_questions(session) == [
        item.strip().strip('"') for item in keys.split(",")
    ]


@then(parsers.parse('у Jellyfin є користувач "{name}" з паролем "{password}"'))
def user_has_password(
    session: Session, jellyfin: FakeJellyfinServer, name: str, password: str
) -> None:
    assert session.error is None, session.error
    assert jellyfin.can_sign_in(name, password)


@then(parsers.parse('користувач "{name}" не адміністратор'))
def not_admin(jellyfin: FakeJellyfinServer, name: str) -> None:
    assert jellyfin.users[name]["Policy"]["IsAdministrator"] is False


@then(parsers.parse('користувачу "{name}" видно всі бібліотеки'))
def sees_all(session: Session, jellyfin: FakeJellyfinServer, name: str) -> None:
    assert session.error is None, session.error
    assert jellyfin.users[name]["Policy"]["EnableAllFolders"] is True


@then(parsers.parse("у Jellyfin є {count:d} бібліотек"))
def library_count(jellyfin: FakeJellyfinServer, count: int) -> None:
    assert len(jellyfin.libraries) == count


@then(parsers.parse("кожен із {count:d} випадкових паролів tv складається з 6 цифр"))
def six_digits(count: int) -> None:
    pins = [random_pin() for _ in range(count)]
    assert all(re.fullmatch(r"[0-9]{6}", pin) for pin in pins), pins


@then("Jellyfin не створював і не змінював користувачів")
def users_untouched(session: Session, jellyfin: FakeJellyfinServer) -> None:
    assert session.error is None, session.error
    assert "POST /Users/New" not in jellyfin.calls
    assert not [call for call in jellyfin.calls if "Password" in call]


@then(parsers.parse("Jellyfin створив користувача tv рівно {count:d} раз"))
def users_created(session: Session, jellyfin: FakeJellyfinServer, count: int) -> None:
    assert session.error is None, session.error
    assert jellyfin.calls.count("POST /Users/New") == count


# --- Тоді: підсумок і запуск --------------------------------------------------------------------


@then(parsers.parse('пароль "{pin}" показаний у виводі рівно один раз'))
def pin_shown_once(session: Session, pin: str) -> None:
    assert session.error is None, session.error
    assert sum(line.count(pin) for line in session.output) == 1


@then(
    parsers.parse(
        'пароль "{pin}" не записаний у налаштування, журнали й запити до Jellyfin'
    )
)
def pin_not_leaked(
    session: Session,
    jellyfin: FakeJellyfinServer,
    caplog: pytest.LogCaptureFixture,
    pin: str,
) -> None:
    assert pin not in session.env_path.read_text()
    assert pin not in caplog.text
    assert not any(pin in call for call in jellyfin.calls)


@then(parsers.parse("служби перезапущені по черзі: {units}"))
def restarted_in_order(session: Session, tv_pass: TvPass, units: str) -> None:
    assert session.error is None, session.error
    assert tv_pass.launcher.restarted == [
        item.strip().strip('"') for item in units.split(",")
    ]


@then(parsers.parse('першою перезапущена "{unit}" у кожному запуску'))
def migrate_first(tv_pass: TvPass, unit: str) -> None:
    restarted = tv_pass.launcher.restarted
    assert len(restarted) == 6
    assert restarted[0] == unit
    assert restarted[3] == unit


# --- Тоді: slate tv -----------------------------------------------------------------------------

LINE = "-" * 31
SHOWN_ONCE = "Пароль показаний один раз; загубиш — виконай slate tv ще раз."


@then(
    parsers.parse(
        'вивід майстра закінчується блоком для телевізора з новим паролем "{pin}"'
    )
)
def ends_with_new_password_block(session: Session, pin: str) -> None:
    assert session.error is None, session.error
    assert session.output[-9:] == [
        "",
        "",
        LINE,
        "На цьому комп'ютері: http://192.168.1.20:8000/",
        "На телевізорі: http://192.168.1.20:8096",
        "Ім'я користувача: tv",
        f"Пароль: {pin}",
        "",
        SHOWN_ONCE,
    ]


@then("вивід майстра закінчується блоком для телевізора з незмінним паролем")
def ends_with_unchanged_password_block(session: Session) -> None:
    assert session.error is None, session.error
    assert session.output[-7:] == [
        "",
        "",
        LINE,
        "На цьому комп'ютері: http://192.168.1.20:8000/",
        "На телевізорі: http://192.168.1.20:8096",
        "Ім'я користувача: tv",
        "Пароль: той самий, що й раніше; новий дасть slate tv",
    ]


@then("вивід slate tv точно такий:")
def tv_output_exact(session: Session, docstring: str) -> None:
    assert session.error is None, session.error
    assert session.output == docstring.splitlines()


@then(
    parsers.parse(
        'вивід slate tv закінчується новим паролем "{pin}" і текстом про одноразовий пароль'
    )
)
def tv_ends_with_new_password(session: Session, pin: str) -> None:
    assert session.error is None, session.error
    assert session.output[-3:] == [f"Новий пароль: {pin}", "", SHOWN_ONCE]


@then(parsers.parse('команда зупинилась з одним повідомленням про "{text}"'))
def one_message(session: Session, text: str) -> None:
    assert isinstance(session.error, SetupError)
    message = str(session.error)
    assert text in message
    assert "\n" not in message
    assert "Traceback" not in message
    assert session.output == []


# --- Тоді: кришка -------------------------------------------------------------------------------


@then("майстер питав про кришку")
def asked_lid(session: Session) -> None:
    assert session.error is None, session.error
    assert "lid:ignore" in session.asked


@then("майстер не питав про кришку")
def not_asked_lid(session: Session) -> None:
    assert session.error is None, session.error
    assert "lid:ignore" not in session.asked


@then(parsers.parse("майстер питав про кришку рівно {count:d} раз"))
def asked_lid_times(session: Session, count: int) -> None:
    assert session.error is None, session.error
    assert session.asked.count("lid:ignore") == count


@then("закрита кришка не присипляє сервер")
def lid_ignored(session: Session, lid: LidWorld) -> None:
    assert session.error is None, session.error
    text = lid.conf.read_text()
    for option in (
        "HandleLidSwitch",
        "HandleLidSwitchExternalPower",
        "HandleLidSwitchDocked",
    ):
        assert f"{option}=ignore" in text.splitlines()


@then("налаштування кришки лежить у постійному файлі systemd-logind")
def lid_persistent(lid: LidWorld) -> None:
    assert lid.conf.parent == lid.conf_dir
    assert lid.conf.read_text().startswith("[Login]")


@then("systemd-logind перечитав налаштування")
def logind_reloaded(lid: LidWorld) -> None:
    assert lid.reloads == 1


@then(parsers.parse("systemd-logind перечитав налаштування рівно {count:d} раз"))
def logind_reloaded_times(lid: LidWorld, count: int) -> None:
    assert lid.reloads == count


@then("systemd-logind нічого не перечитував")
def logind_not_reloaded(lid: LidWorld) -> None:
    assert lid.reloads == 0


@then("файлу налаштувань кришки нема")
def no_lid_file(lid: LidWorld) -> None:
    assert not lid.conf.exists()
