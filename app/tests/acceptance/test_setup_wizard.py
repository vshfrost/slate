"""Кроки для features/setup_wizard.feature."""

import json
import stat
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.setup.wizard import Setup, SetupError, UnknownStep
from bootstrap.cli import main
from infrastructure.setup.prompts import ConsolePrompter
from tests.support.setup import Session, simple_steps

scenarios("features/setup_wizard.feature")


@given(parsers.parse("файл налаштувань з текстом"))
def env_with_text(session: Session, docstring: str) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(docstring + "\n")
    session.env_path.chmod(0o600)


@given(parsers.parse('файл налаштувань з правами 0644 і текстом "{text}"'))
def env_with_mode(session: Session, text: str) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(text + "\n")
    session.env_path.chmod(0o644)


def _run(session: Session, only: str | None) -> None:
    setup = Setup(simple_steps(session), session.prompter(), session.settings)
    try:
        setup.run(only)
    except SetupError as error:
        session.error = error


@when("запускають майстер без назви кроку")
def run_all(session: Session) -> None:
    _run(session, None)


@when(parsers.parse('запускають крок "{name}"'))
def run_one(session: Session, name: str) -> None:
    _run(session, name)


@when(parsers.parse('запускають крок "{name}" без відповіді "{key}"'))
def run_without_answer(session: Session, name: str, key: str) -> None:
    session.answers.pop(key, None)
    _run(session, name)


@when(parsers.parse('запускають команду "{line}"'))
def run_command(
    session: Session, line: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(line.removeprefix("slate ").split())
    session.answers["__code__"] = str(stopped.value.code)
    captured = capsys.readouterr()
    session.output.extend((captured.out + captured.err).splitlines())


@when(
    parsers.parse('запускають команду "{line}" з порожніми відповідями'),
)
def run_command_with_empty_answers(
    session: Session,
    line: str,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Відповіді з файлу: питання не чекають людини, а файл налаштувань — свій, не системний."""
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps({"SLATE_TMDB_API_KEY": ""}))
    arguments = line.removeprefix("slate ").split()
    arguments += ["--answers", str(answers), "--env-file", str(tmp_path / "slate.env")]
    with pytest.raises(SystemExit) as stopped:
        main(arguments)
    session.answers["__code__"] = str(stopped.value.code)
    captured = capsys.readouterr()
    session.output.extend((captured.out + captured.err).splitlines())


@then(parsers.parse('виконано кроки "{names}"'))
def ran(session: Session, names: str) -> None:
    assert session.error is None
    assert session.ran == names.split(", ")


@then(parsers.parse('крок "{name}" не виконувався'))
def not_ran(session: Session, name: str) -> None:
    assert name not in session.ran


@then(parsers.parse('у файлі налаштувань є "{text}"'))
def env_contains(session: Session, text: str) -> None:
    lines = session.env_path.read_text().splitlines()
    assert all(line in lines for line in text.replace("\\n", "\n").splitlines())


@then(parsers.parse('значення "{key}" у файлі налаштувань "{value}"'))
def env_value(session: Session, key: str, value: str) -> None:
    assert session.settings.read()[key] == value


@then("файл налаштувань має текст")
def env_text(session: Session, docstring: str) -> None:
    assert session.env_path.read_text() == docstring + "\n"


@then("права файлу налаштувань 0600")
def env_mode(session: Session) -> None:
    assert stat.S_IMODE(session.env_path.stat().st_mode) == 0o600


@then(parsers.parse('майстер відхилив крок "{name}" зі списком "{available}"'))
def unknown(session: Session, name: str, available: str) -> None:
    assert isinstance(session.error, UnknownStep)
    assert session.error.name == name
    assert list(session.error.available) == available.split(", ")
    assert session.ran == []


@then(parsers.parse("команда завершилась кодом {code:d}"))
def exit_code(session: Session, code: int) -> None:
    assert session.answers["__code__"] == str(code)


@then(parsers.parse('у виводі команди є "{text}"'))
def command_output_has(session: Session, text: str) -> None:
    assert any(text in line for line in session.output)


# Консоль: ввід підміняємо, щоб перевірити, що секрет іде лише через прихований ввід.
class _Console:
    def __init__(self) -> None:
        self.plain_reads: list[str] = []
        self.secret_reads: list[str] = []
        self.written: list[str] = []
        self.typed = ""

    def read(self, prompt: str) -> str:
        self.plain_reads.append(prompt)
        return self.typed

    def read_secret(self, prompt: str) -> str:
        self.secret_reads.append(prompt)
        return self.typed

    def prompter(self) -> ConsolePrompter:
        return ConsolePrompter(
            read=self.read, read_secret=self.read_secret, write=self.written.append
        )


@pytest.fixture
def console() -> _Console:
    return _Console()


@when(parsers.parse('у консолі просять секрет "{text}" і людина вводить "{typed}"'))
def console_secret(console: _Console, session: Session, text: str, typed: str) -> None:
    console.typed = typed
    session.answers["__hidden__"] = console.prompter().ask_secret("TOKEN", text)


@then("секрет прочитано через прихований ввід")
def secret_read_hidden(console: _Console, session: Session) -> None:
    assert console.secret_reads
    assert not console.plain_reads
    assert session.answers["__hidden__"] == "s3cret"


@then(parsers.parse('у виводі консолі немає "{text}"'))
def console_lacks(console: _Console, text: str) -> None:
    assert not any(text in line for line in console.written + console.secret_reads)


@when(
    parsers.parse(
        'у консолі питають "{text}" з типовим "{default}" і людина тисне Enter'
    )
)
def console_default(
    console: _Console, session: Session, text: str, default: str
) -> None:
    console.typed = ""
    session.answers["__answer__"] = console.prompter().ask("PORT", text, default)


@then(parsers.parse('відповідь "{expected}"'))
def console_answer(session: Session, expected: str) -> None:
    assert session.answers["__answer__"] == expected
