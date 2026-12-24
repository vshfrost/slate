"""Плагін pytest для infra/ci/ci.sh: `--shard=i/N` лишає i-ту з N частин зібраних тестів.

Ділиться те, що зібрав сам pytest, тому новий файл чи тека потрапляють у якусь частину без змін тут. Файл тестів іде
в одну частину цілим, крім названих у SPLIT; частини вирівнюються за виміряним часом файлів (SECONDS впливає лише на
рівність).
Наприкінці частина друкує час кожного свого файлу: з лога CI беруться числа для SECONDS.
"""

from __future__ import annotations

from collections import Counter

import pytest

# Файли від 1 с: медіана трьох прогонів CI 2026-12-24 (51552023090, 51552294532, 51552393866). Решта й нові файли —
# по DEFAULT_SECONDS. Оновлюючи, відніми в кожному прогоні «найдовший setup» частини від його файлу: це старт
# Postgres, один на частину, хоч який файл перший. Файл зі SPLIT друкується в кількох частинах: його час — сума по них,
# а старт Postgres віднімається там, де він стався.
SECONDS = {
    "tests/acceptance/test_search.py": 33.8,
    "tests/acceptance/test_job_parallel.py": 17.7,
    "tests/acceptance/test_board_search.py": 8.3,
    "tests/acceptance/test_watched.py": 8.0,
    "tests/acceptance/test_waitlist.py": 6.4,
    "tests/acceptance/test_board_title.py": 5.7,
    "tests/acceptance/test_migrations.py": 5.5,
    "tests/acceptance/test_torrent_file.py": 3.9,
    "tests/acceptance/test_legacy_import.py": 3.8,
    "tests/acceptance/test_telegram_updates.py": 3.7,
    "tests/acceptance/test_setup_rerun.py": 3.6,
    "tests/acceptance/test_remux.py": 3.5,
    "tests/acceptance/test_telegram_find.py": 3.3,
    "tests/acceptance/test_doctor.py": 3.1,
    "tests/acceptance/test_board_settings.py": 3.0,
    "tests/acceptance/test_board_wall.py": 2.8,
    "tests/acceptance/test_board_prowlarr.py": 2.7,
    "tests/acceptance/test_board_qbittorrent.py": 2.4,
    "tests/acceptance/test_board_waitlist.py": 2.2,
    "tests/acceptance/test_settings.py": 2.2,
    "tests/acceptance/test_now.py": 2.1,
    "tests/acceptance/test_board_title_note.py": 1.8,
    "tests/acceptance/test_install_all.py": 1.8,
    "tests/acceptance/test_api_lan_guard.py": 1.7,
    "tests/acceptance/test_channels_delivery.py": 1.7,
    "tests/acceptance/test_setup_qbittorrent.py": 1.7,
    "tests/acceptance/test_telegram_note.py": 1.7,
    "tests/acceptance/test_chat_access.py": 1.6,
    "tests/acceptance/test_setup_auto.py": 1.6,
    "tests/acceptance/test_board_account.py": 1.6,
    "tests/acceptance/test_chat_channel.py": 1.5,
    "tests/acceptance/test_now_remove.py": 1.4,
    "tests/acceptance/test_series.py": 1.4,
    "tests/acceptance/test_setup_tv.py": 1.4,
    "tests/unit/application/test_actor.py": 1.4,
    "tests/unit/application/test_chat_commands.py": 1.4,
    "tests/acceptance/test_telegram.py": 1.3,
    "tests/acceptance/test_setup_trackers.py": 1.2,
    "tests/unit/application/test_envfile.py": 1.1,
    "tests/acceptance/test_composition.py": 1.0,
    "tests/acceptance/test_identity.py": 1.0,
    "tests/acceptance/test_job_queue.py": 1.0,
    "tests/acceptance/test_release_quality.py": 1.0,
    "tests/unit/application/test_contracts.py": 1.0,
    "tests/unit/test_qbittorrent_folder.py": 1.0,
}
DEFAULT_SECONDS = 0.3
# Файл → на скільки шматків його ділити: надто довгий, щоб іти в одну частину цілим. Шматок k з n — кожен n-й тест
# файлу, починаючи з k-го: важкі сусідні сценарії розходяться по шматках, а порядок у частині лишається як у файлі.
# Тести такого файлу не мають залежати один від одного.
SPLIT = {"tests/acceptance/test_search.py": 2}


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

    # Одиниця поділу — файл або шматок файлу зі SPLIT: (файл, номер шматка).
    units: dict[tuple[str, int], list[str]] = {}
    seen: Counter[str] = Counter()
    for item in items:
        module = item.nodeid.split("::")[0]
        units.setdefault((module, seen[module] % SPLIT.get(module, 1)), []).append(item.nodeid)
        seen[module] += 1
    weights = {unit: SECONDS.get(unit[0], DEFAULT_SECONDS) / SPLIT.get(unit[0], 1) for unit in units}

    # Найдовші одиниці першими, кожна — у найкоротшу на цю мить частину; порядок однаковий у всіх частинах.
    loads = [0.0] * int(total)
    own: set[str] = set()
    for unit in sorted(units, key=lambda unit: (-weights[unit], unit)):
        lightest = loads.index(min(loads))
        loads[lightest] += weights[unit]
        if lightest == int(index) - 1:
            own.update(units[unit])

    selected = [item for item in items if item.nodeid in own]
    config.hook.pytest_deselected(items=[item for item in items if item.nodeid not in own])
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
