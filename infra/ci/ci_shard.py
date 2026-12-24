"""Плагін pytest для infra/ci/ci.sh: `--shard=i/N` лишає i-ту з N частин зібраних тестів.

Ділиться те, що зібрав сам pytest, тому новий файл чи тека потрапляють у якусь частину без змін тут. Файл тестів іде
в одну частину цілим; частини вирівнюються за кількістю тестів, причому тест із базою вважається значно повільнішим.
Наприкінці частина друкує час кожного свого файлу: з лога CI беруться числа для рівності частин.
"""

from __future__ import annotations

from collections import Counter

import pytest

# У скільки разів тест із базою повільніший за тест без неї (грубо): лише для рівності частин.
DATABASE_TEST_WEIGHT = 20


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--shard", help="i/N: лише i-та з N частин тестів")


@pytest.hookimpl(trylast=True)  # після -k і -m: ділиться те, що справді піде в прогін
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    spec = config.getoption("--shard")
    if spec is None:
        return
    index, _, total = spec.partition("/")
    if not (index.isdigit() and total.isdigit() and 1 <= int(index) <= int(total)):
        raise pytest.UsageError(f"--shard: очікується i/N з 1 ≤ i ≤ N, а не {spec!r}")

    weights: Counter[str] = Counter()
    for item in items:
        database = "database_url" in getattr(item, "fixturenames", ())
        weights[item.nodeid.split("::")[0]] += DATABASE_TEST_WEIGHT if database else 1

    # Найважчі файли першими, кожен — у найлегшу на цю мить частину; порядок однаковий у всіх частинах.
    loads = [0] * int(total)
    own: set[str] = set()
    for module in sorted(weights, key=lambda name: (-weights[name], name)):
        lightest = loads.index(min(loads))
        loads[lightest] += weights[module]
        if lightest == int(index) - 1:
            own.add(module)

    selected = [item for item in items if item.nodeid.split("::")[0] in own]
    config.hook.pytest_deselected(items=[item for item in items if item.nodeid.split("::")[0] not in own])
    items[:] = selected


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter, config: pytest.Config) -> None:
    if config.getoption("--shard") is None:
        return
    reports = [r for group in terminalreporter.stats.values() for r in group if isinstance(r, pytest.TestReport)]
    seconds: Counter[str] = Counter()
    for report in reports:  # setup, call і teardown — окремі звіти
        seconds[report.nodeid.split("::")[0]] += report.duration

    terminalreporter.section(f"час файлів, с (частина {config.getoption('--shard')})")
    for module, total in sorted(seconds.items(), key=lambda pair: (-pair[1], pair[0])):
        terminalreporter.write_line(f"{total:7.1f}  {module}")
    # Фікстури сесії (старт Postgres) лягають у setup першого тесту, тобто завищують час його файлу.
    setups = [r for r in reports if r.when == "setup"]
    if setups:
        slowest = max(setups, key=lambda r: r.duration)
        terminalreporter.write_line(f"найдовший setup: {slowest.duration:.1f}  {slowest.nodeid}")
