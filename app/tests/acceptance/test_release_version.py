"""Кроки для features/release_version.feature."""

from dataclasses import dataclass

import pytest
from pytest_bdd import parsers, scenarios, then, when

from bootstrap.cli import main
from bootstrap.version import version_from_tag

scenarios("features/release_version.feature")


@dataclass
class Outcome:
    version: str | None = None
    rejected: bool = False
    output: str = ""


@pytest.fixture
def outcome() -> Outcome:
    return Outcome()


@when(parsers.parse('збирають реліз за тегом "{tag}"'))
def build_by_tag(outcome: Outcome, tag: str) -> None:
    try:
        outcome.version = version_from_tag(tag)
    except ValueError:
        outcome.rejected = True


@when('запускають "slate --version"')
def run_version(outcome: Outcome, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--version"])
    assert stopped.value.code == 0
    outcome.output = capsys.readouterr().out


@then(parsers.parse('версія релізу "{version}"'))
def release_version(outcome: Outcome, version: str) -> None:
    assert outcome.version == version


@then("тег відхилено")
def tag_rejected(outcome: Outcome) -> None:
    assert outcome.rejected


@then(parsers.parse('виведено "{line}"'))
def printed(outcome: Outcome, line: str) -> None:
    assert outcome.output == f"{line}\n"
