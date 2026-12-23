"""Плагін pytest для infra/ci/check.sh: називає причину, коли Postgres для BDD не піднявся.

Без нього причина губиться в трасуваннях помилок кожного сценарію.
"""

from __future__ import annotations

from collections.abc import Generator

import pytest

# Фікстури з app/tests/acceptance/conftest.py: контейнер і схема в ньому.
POSTGRES_FIXTURES = ("postgres", "database_url")
causes: list[str] = []


@pytest.hookimpl(wrapper=True)
def pytest_fixture_setup(
    fixturedef: pytest.FixtureDef[object],
) -> Generator[None, object, object]:
    try:
        return (yield)
    except Exception as exc:
        # database_url падає тим самим винятком, що й postgres, тому досить першої причини.
        if fixturedef.argname in POSTGRES_FIXTURES and not causes:
            causes.append(f"{type(exc).__name__}: {exc}")
        raise


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    for cause in causes:
        terminalreporter.write_line(
            f"✖ Postgres для BDD не піднявся (чи запущено Docker?): {cause}", red=True
        )
