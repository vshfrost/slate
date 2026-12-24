#!/usr/bin/env bash
# Швидка локальна перевірка (≤ ~2 хв), одна синхронна команда. Повний CI — infra/ci/ci.sh (лише на GitHub).
#   infra/ci/check.sh                 → тести лише зі змінених файлів відносно origin/main
#   infra/ci/check.sh <файл>...       → ті самі перевірки, але тести лише з указаних шляхів
# Без аргументів спершу йде red-check (red_check.py) по комітах гілки від origin/main; незакомічені зміни він не бачить.
# Його провал не спиняє решту перевірок, але скрипт завершиться з помилкою.
# Потрібен uv; для змін у web/ ще Node.js і `npm --prefix web ci`.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$repo"

step() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }

# pytest (зокрема той, що його запускає red-check) окремо називає причину, якщо Postgres для BDD не піднявся.
export PYTHONPATH="$repo/infra/ci${PYTHONPATH:+:$PYTHONPATH}"
export PYTEST_ADDOPTS="${PYTEST_ADDOPTS:-} -p postgres_notice"

# red-check іде першим: коли є лише test: коміти, pytest нижче падає, і set -e не дав би дійти до нього.
red_failed=0
step "red-check: тести гілки були червоними до коду"
if [ "$#" -gt 0 ]; then
  echo "red-check пропущено: перевіряються лише вказані файли"
elif ! git rev-parse --verify -q origin/main >/dev/null; then
  echo "red-check пропущено: нема origin/main"
else
  GITHUB_BASE_REF=main uv run --no-project python infra/ci/red_check.py || red_failed=1
fi

if [ "$#" -gt 0 ]; then
  changed=("$@")
else
  changed=()
  if git rev-parse --verify -q origin/main >/dev/null; then
    while IFS= read -r f; do changed+=("$f"); done < <(
      { git diff --name-only --diff-filter=d origin/main; git ls-files --others --exclude-standard; } | sort -u
    )
  else
    echo "нема origin/main: тести змінених файлів пропущено (передай шляхи аргументами)" >&2
  fi
fi

if [ -d app ]; then
  tests=()
  for f in ${changed[@]+"${changed[@]}"}; do
    case "$f" in
      app/tests/*.py) [ -f "$f" ] && tests+=("${f#app/}") ;;
    esac
  done

  cd "$repo/app"

  step "app: ruff lint + format"
  uv run ruff check .
  uv run ruff format --check .

  step "app: mypy --strict"
  uv run mypy

  if [ -n "${tests[*]-}" ]; then
    step "app: pytest"
    uv run pytest -q "${tests[@]}"
  else
    step "app: pytest пропущено (нема змінених тестових файлів)"
  fi
  cd "$repo"
fi

if [ -d web ] && [ -d web/node_modules ]; then
  web_changed=0
  for f in ${changed[@]+"${changed[@]}"}; do
    case "$f" in web/*) web_changed=1 ;; esac
  done
  if [ "$web_changed" = 1 ]; then
    step "web: типи, лінт, тести"
    npm --prefix web run typecheck
    npm --prefix web run lint
    npm --prefix web test
  else
    step "web: пропущено (нема змінених файлів web/)"
  fi
elif [ -d web ]; then
  step "web: пропущено (нема web/node_modules; npm --prefix web ci)"
fi

if [ "$red_failed" = 1 ]; then
  printf '\n\033[1;31m✖ red-check не пройдено\033[0m (вивід на початку)\n' >&2
  exit 1
fi

printf '\n\033[1;32m✔ Локальна перевірка пройдена\033[0m (повний CI — на GitHub)\n'
