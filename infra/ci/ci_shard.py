"""Плагін pytest для infra/ci/ci.sh: `--shard=i/N` лишає i-ту з N частин зібраних тестів.

Ділиться те, що зібрав сам pytest, тому новий файл чи тека потрапляють у якусь частину без змін тут. Файл тестів іде
в одну частину цілим; частини вирівнюються за виміряним часом файлів (SECONDS впливає лише на рівність).
Наприкінці частина друкує час кожного свого файлу: з лога CI беруться числа для SECONDS.
"""

from __future__ import annotations

from collections import Counter

import pytest

# Найповільніші файли, секунди з прогону CI (2026-12). Решта й нові файли — по DEFAULT_SECONDS.
# Оновлюючи, відніми «найдовший setup» частини від його файлу: це старт Postgres, один на частину, хоч який файл перший.
SECONDS = {
    "tests/acceptance/test_search.py": 47.6,
    "tests/acceptance/test_job_parallel.py": 17.5,
    "tests/acceptance/test_waitlist.py": 11.2,
    "tests/acceptance/test_watched.py": 10.4,
    "tests/acceptance/test_board_search.py": 9.5,
    "tests/acceptance/test_board_title.py": 7.1,
    "tests/acceptance/test_migrations.py": 5.9,
    "tests/acceptance/test_legacy_import.py": 5.3,
    "tests/acceptance/test_remux.py": 5.1,
    "tests/acceptance/test_doctor.py": 4.4,
    "tests/acceptance/test_telegram_updates.py": 4.1,
    "tests/acceptance/test_setup_rerun.py": 3.8,
    "tests/acceptance/test_telegram_find.py": 3.8,
    "tests/acceptance/test_board_settings.py": 3.7,
    "tests/acceptance/test_torrent_file.py": 3.7,
    "tests/acceptance/test_now.py": 2.9,
    "tests/acceptance/test_settings.py": 2.9,
    "tests/acceptance/test_board_wall.py": 2.8,
    "tests/acceptance/test_series.py": 2.6,
    "tests/acceptance/test_board_prowlarr.py": 2.5,
    "tests/acceptance/test_board_qbittorrent.py": 2.5,
    "tests/acceptance/test_telegram_note.py": 2.5,
    "tests/acceptance/test_board_waitlist.py": 2.3,
    "tests/acceptance/test_board_title_note.py": 2.2,
    "tests/acceptance/test_setup_qbittorrent.py": 2.1,
}
DEFAULT_SECONDS = 0.6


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

    # Найдовші файли першими, кожен — у найкоротшу на цю мить частину; порядок однаковий у всіх частинах.
    modules = {item.nodeid.split("::")[0] for item in items}
    loads = [0.0] * int(total)
    own: set[str] = set()
    for module in sorted(modules, key=lambda name: (-SECONDS.get(name, DEFAULT_SECONDS), name)):
        lightest = loads.index(min(loads))
        loads[lightest] += SECONDS.get(module, DEFAULT_SECONDS)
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
