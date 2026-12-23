#!/usr/bin/env bash
# Швидка локальна перевірка (≤ ~2 хв), одна синхронна команда. Повний CI — infra/ci/ci.sh (лише на GitHub).
#   infra/ci/check.sh                 → тести лише зі змінених файлів відносно origin/main
#   infra/ci/check.sh <файл>...       → ті самі перевірки, але тести лише з указаних шляхів
# Потрібен uv; для змін у web/ ще Node.js і `npm --prefix web ci`.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$repo"

step() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }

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

printf '\n\033[1;32m✔ Локальна перевірка пройдена\033[0m (повний CI — на GitHub)\n'
