#!/usr/bin/env python3
"""Файли E2E i-ї з N частин: `e2e_shard.py i/N` друкує фільтри для `npx playwright test`, по одному в рядок.

Лише stdlib. Файли беруться з e2e/tests, тому новий файл потрапляє в якусь частину без змін тут; SECONDS впливає
лише на рівність частин. `--shard` Playwright ділить за кількістю тестів, а не за часом, тому тут не годиться.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NoReturn

E2E = Path(__file__).resolve().parents[2] / "e2e"
# Типовий testMatch Playwright.
TEST_FILE = re.compile(r".+\.(spec|test)\.(c|m)?[jt]sx?")
# Найповільніші файли, секунди. Це прогноз після коротших пауз стека E2E (SL-144), ще не замір: онови з прогону CI.
# Решта й нові файли — по DEFAULT_SECONDS.
SECONDS = {
    "waitlist-buttons.spec.ts": 24,
    "download.spec.ts": 18,
    "messenger.spec.ts": 14,
    "now-buttons.spec.ts": 14,
    "chat-failures.spec.ts": 12,
    "search.spec.ts": 10,
    "wikidata.spec.ts": 7,
    "search-buttons.spec.ts": 6,
    "watched.spec.ts": 6,
    "chat.spec.ts": 5,
    "stream.spec.ts": 5,
    "check.spec.ts": 5,
    "waitlist.spec.ts": 5,
    "series.spec.ts": 5,
}
DEFAULT_SECONDS = 4


def fail(text: str) -> NoReturn:
    sys.exit(f"e2e_shard: {text}")


def test_files() -> list[str]:
    """Файли тестів відносно e2e/tests — ті самі, що бере Playwright без фільтрів."""
    config = (E2E / "playwright.config.ts").read_text(encoding="utf-8")
    # Інший набір файлів у конфігу означав би, що частини мовчки щось гублять.
    if 'testDir: "tests"' not in config or re.search(r"\b(testMatch|testIgnore|projects)\b", config):
        fail("playwright.config.ts міняє набір тестових файлів: онови infra/ci/e2e_shard.py")
    tests = E2E / "tests"
    return sorted(p.relative_to(tests).as_posix() for p in tests.rglob("*") if p.is_file() and TEST_FILE.fullmatch(p.name))


def split(files: list[str], total: int) -> list[list[str]]:
    """Найдовші файли першими, кожен — у найкоротшу на цю мить частину."""
    parts: list[list[str]] = [[] for _ in range(total)]
    loads = [0] * total
    for name in sorted(files, key=lambda name: (-SECONDS.get(name, DEFAULT_SECONDS), name)):
        shortest = loads.index(min(loads))
        parts[shortest].append(name)
        loads[shortest] += SECONDS.get(name, DEFAULT_SECONDS)
    return parts


def main() -> None:
    match = re.fullmatch(r"(\d+)/(\d+)", sys.argv[1] if len(sys.argv) == 2 else "")
    if not match or not 1 <= int(match[1]) <= int(match[2]):
        fail("використання: e2e_shard.py i/N з 1 ≤ i ≤ N")
    own = split(test_files(), int(match[2]))[int(match[1]) - 1]
    if not own:
        fail(f"частина {sys.argv[1]} порожня: Playwright без фільтрів прогнав би всі тести")
    for name in own:
        # Фільтр Playwright — регулярний вираз по повному шляху: якорі, щоб chat.spec.ts не взяв board-to-chat.spec.ts.
        print(f"^{re.escape(str(E2E / 'tests' / name))}$")


if __name__ == "__main__":
    main()
