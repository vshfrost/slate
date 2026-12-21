#!/usr/bin/env python3
"""Перевірка червоного стану PR (red-check): тести PR справді були червоними до коду.

Лише stdlib. Запускається в корені репо з infra/ci/ci.sh; діє тільки в pull_request
(змінна GITHUB_BASE_REF), інакше пропускає себе.

1. Червона точка — останній `test:` коміт перед першим не-`test:` комітом у
   merge-base..HEAD (merge-коміти ігноруються).
   Усе, що порівнюється з базою (вибір модулів, «нові» тести), рахується від бази червоної
   точки — merge-base базової гілки і червоної точки, тобто від `main`, від якого гілка
   відгалузилась. Злиття свіжого `main` у гілку після червоного коміту цю базу не зсуває.
2. На червоній точці в тимчасовому git worktree запускається pytest в `app/` лише для
   тестових модулів PR: `test_*.py` під `app/tests/`, додані чи змінені у діапазоні база червоної точки..червона точка,
   і модулі, що посилаються на додані чи змінені `.feature`.
3. Нові тести (є на червоній точці, нема на базі червоної точки) мусять впасти з AssertionError або
   NotImplementedError; будь-який вибраний тест, що впав з іншим типом, або новий тест, що
   пройшов, — провал.

Команда pytest — змінна RED_CHECK_PYTEST (за замовчуванням `uv run pytest`).
"""

from __future__ import annotations

import contextlib
import fnmatch
import os
import posixpath
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from pathlib import Path

TEST_SUBJECT = re.compile(r"^test(\([^)]*\))?!?:")
ALLOWED_TYPES = {"AssertionError", "NotImplementedError"}
TESTS_DIR = "app/tests/"
STRING_LITERAL = re.compile(r"""["']([^"'\n]+)["']""")
NODE_ID = re.compile(r"^(\S+?\.py)::(.+)$")
EXCEPTION_LINE = re.compile(r"([A-Za-z_][\w.]*)(?::|$)")
FIXTURE_MISSING = re.compile(r"fixture '[^']+' not found")


def say(text: str = "", *, error: bool = False) -> None:
    print(text, file=sys.stderr if error else sys.stdout, flush=True)


def git(root: Path, *args: str, check: bool = True) -> str:
    done = subprocess.run(
        ["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, text=True, check=False
    )
    if check and done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def git_lines(root: Path, command: str, *args: str) -> list[str]:
    """Вивід команди з `-z` (імена без екранування), розбитий на елементи."""
    return [item for item in git(root, command, "-z", *args).split("\0") if item]


@contextlib.contextmanager
def worktree(root: Path, rev: str) -> Iterator[Path]:
    """Тимчасовий `git worktree` на коміті; прибирається і після помилки."""
    tmp = Path(tempfile.mkdtemp(prefix="red-check-"))
    path = tmp / "wt"
    try:
        git(root, "worktree", "add", "--detach", "--quiet", str(path), rev)
        yield path
    finally:
        git(root, "worktree", "remove", "--force", str(path), check=False)
        shutil.rmtree(tmp, ignore_errors=True)
        git(root, "worktree", "prune", check=False)


def red_point(root: Path, merge_base: str) -> tuple[str, str] | None:
    """(sha, subject) останнього test: коміту перед першим не-test: комітом; merge-коміти не рахуються."""
    log = git(root, "log", "--no-merges", "--topo-order", "--reverse", "--format=%H%x00%s", f"{merge_base}..HEAD")
    red = None
    for line in log.splitlines():
        sha, _, subject = line.partition("\0")
        if not TEST_SUBJECT.match(subject):
            break
        red = (sha, subject)
    return red


def select_modules(root: Path, merge_base: str, red: str) -> list[str]:
    """Тестові модулі PR відносно app/: змінені в merge-base..red і ті, що посилаються на змінені .feature."""
    changed = git_lines(root, "diff", "--name-only", "--no-renames", "--diff-filter=d", merge_base, red)
    in_tests = [p for p in changed if p.startswith(TESTS_DIR)]
    features = {p for p in in_tests if p.endswith(".feature")}
    selected = {p for p in in_tests if fnmatch.fnmatch(posixpath.basename(p), "test_*.py")}
    if features:
        for path in git_lines(root, "ls-tree", "-r", "--name-only", red, "--", TESTS_DIR):
            if path in selected or not fnmatch.fnmatch(posixpath.basename(path), "test_*.py"):
                continue
            source = git(root, "show", f"{red}:{path}")
            for literal in STRING_LITERAL.findall(source):
                target = posixpath.normpath(posixpath.join(posixpath.dirname(path), literal))
                if target in features or any(f.startswith(target + "/") for f in features):
                    selected.add(path)
                    break
    return sorted(p[len("app/") :] for p in selected)


def key_of_node_id(node_id: str) -> tuple[str, str] | None:
    """`tests/a.py::C::t[p]` → (classname, name) у тому вигляді, як їх пише junit."""
    match = NODE_ID.match(node_id.strip())
    if not match:
        return None
    head, bracket, params = match.group(2).partition("[")
    parts = head.split("::")
    classname = ".".join([match.group(1)[: -len(".py")].replace("/", "."), *parts[:-1]])
    return classname, parts[-1] + bracket + params


def base_keys(root: Path, merge_base: str, modules: list[str], pytest_cmd: list[str]) -> set[tuple[str, str]]:
    """Тести, що вже є на merge-base (модулі, яких там нема, нічого не дають)."""
    existing = [
        m
        for m in modules
        if subprocess.run(
            ["git", "cat-file", "-e", f"{merge_base}:app/{m}"], cwd=root, capture_output=True, check=False
        ).returncode
        == 0
    ]
    if not existing:
        return set()
    with worktree(root, merge_base) as wt:
        done = subprocess.run(
            [*pytest_cmd, "--collect-only", "-q", *existing],
            cwd=wt / "app",
            capture_output=True,
            text=True,
            check=False,
        )
    if done.returncode not in (0, 5):
        say(f"red-check: попередження: збір тестів на merge-base завершився з кодом {done.returncode}", error=True)
    keys = (key_of_node_id(line) for line in done.stdout.splitlines())
    return {key for key in keys if key}


def error_type(element: ET.Element) -> tuple[str, str]:
    """(тип винятку, рядок-пояснення) з <failure>/<error> junit: останній блок рядків `E …`, далі message."""
    text = element.text or ""
    blocks: list[list[str]] = [[]]
    for line in text.splitlines():
        if line == "E" or line.startswith("E "):
            blocks[-1].append(line[1:].strip())
        elif blocks[-1]:
            blocks.append([])  # новий блок: ланцюжок винятків, береться останній
    lines = blocks[-1] or (blocks[-2] if len(blocks) > 1 else [])
    message = (element.get("message") or "").splitlines()[:1]
    for line in [*lines, *message]:
        if re.match(r"assert\b", line):
            return "AssertionError", line
        match = EXCEPTION_LINE.match(line)
        if match:
            return match.group(1).rsplit(".", 1)[-1], line
    missing = FIXTURE_MISSING.search(text)
    if missing:
        return "FixtureLookupError", missing.group(0)
    return "невідомий тип", message[0] if message else ""


def display_id(classname: str, name: str, modules: list[str]) -> str:
    """Читабельний id: шлях модуля відносно app/ + класи + ім'я."""
    for module in sorted(modules, key=len, reverse=True):
        dotted = module[: -len(".py")].replace("/", ".")
        if name == dotted and not classname:
            return module
        if classname == dotted or classname.startswith(dotted + "."):
            classes = [c for c in classname[len(dotted) :].split(".") if c]
            return "::".join([module, *classes, name])
    return f"{classname}::{name}" if classname else name


def run_red(root: Path, red: str, modules: list[str], pytest_cmd: list[str]) -> ET.Element | None:
    """Прогін вибраних модулів на червоній точці; повертає корінь junit або None."""
    with tempfile.TemporaryDirectory(prefix="red-check-junit-") as out, worktree(root, red) as wt:
        junit = Path(out) / "junit.xml"
        done = subprocess.run(
            [*pytest_cmd, f"--junitxml={junit}", "--tb=short", "-q", *modules],
            cwd=wt / "app",
            stdout=sys.stderr,  # вивід pytest — діагностика; вердикт red-check — у stdout
            check=False,
        )
        if not junit.exists():
            say(f"red-check: pytest не створив junit-звіт (код {done.returncode})", error=True)
            return None
        return ET.parse(junit).getroot()


def main() -> int:
    base_name = os.environ.get("GITHUB_BASE_REF", "")
    if not base_name:
        say("red-check: пропущено (не pull_request: нема GITHUB_BASE_REF)")
        return 0

    try:
        root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
        base_ref = f"origin/{base_name}"
        merge_base = git(root, "merge-base", base_ref, "HEAD").strip()
    except (RuntimeError, OSError) as exc:
        say(f"red-check: база origin/{base_name} недосяжна ({exc}); checkout потребує fetch-depth: 0", error=True)
        return 1

    found = red_point(root, merge_base)
    if found is None:
        say("red-check: no test: commits перед першим не-test: комітом PR — перевіряти нічого")
        return 0
    red, subject = found
    red_base = git(root, "merge-base", base_ref, red).strip()
    say(f"red-check: червона точка {red[:7]} {subject}")

    modules = select_modules(root, red_base, red)
    if not modules:
        say("red-check: немає тестових модулів app/tests/ у змінах до червоної точки — перевіряти нічого")
        return 0
    say("red-check: тестові модулі PR: " + ", ".join(modules))

    pytest_cmd = shlex.split(os.environ.get("RED_CHECK_PYTEST") or "uv run pytest")
    known = base_keys(root, red_base, modules, pytest_cmd)
    report = run_red(root, red, modules, pytest_cmd)
    if report is None:
        return 1

    problems: list[str] = []
    new_failing = 0
    for case in report.iter("testcase"):
        classname, name = case.get("classname", ""), case.get("name", "")
        test_id = display_id(classname, name, modules)
        is_new = (classname, name) not in known
        broken = [child for child in case if child.tag in ("failure", "error")]
        for child in broken:
            kind, detail = error_type(child)
            if kind in ALLOWED_TYPES:
                new_failing += is_new
            else:
                problems.append(f"{test_id}: {kind} — {detail}" if detail else f"{test_id}: {kind}")
        if is_new and not broken and not any(child.tag == "skipped" for child in case):
            problems.append(f"{test_id}: новий тест пройшов на червоній точці (мав впасти: AssertionError/NotImplementedError)")

    if problems:
        say("red-check: червоний стан не підтверджено:")
        for problem in problems:
            say(f"  ✖ {problem}")
        return 1
    say(f"red-check: ✔ червоний стан підтверджено (нових тестів, що падають як треба: {new_failing})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
