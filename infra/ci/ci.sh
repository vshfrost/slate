#!/usr/bin/env bash
# Повний CI-прогін. Той самий скрипт запускається локально і в GitHub Actions.
#   infra/ci/ci.sh             → усе послідовно
#   infra/ci/ci.sh <частина>   → одна частина; так їх паралельно запускає .github/workflows/ci.yml:
#       lint | tests [i/N] | coverage | web | red-check | release | e2e [i/N]
# Секретів не потребує; потрібні uv, Docker і Linux x86_64.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
# Покриття частин `tests i/N`: coverage.<i>-of-<N>; їх зводить `coverage`.
coverage_parts="$repo/coverage-parts"

step() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }
fail() { echo "$*" >&2; exit 1; }

app_deps() {
  cd "$repo/app"
  step "app: залежності (строго за uv.lock)"
  uv sync --locked
}

lint() {
  cd "$repo/app"

  step "app: ruff lint + format"
  uv run ruff check .
  uv run ruff format --check .

  step "app: mypy --strict"
  uv run mypy

  step "lint-imports: межі шарів"
  uv run lint-imports

  step "Unit: core-only тести (без інфраструктурних пакетів)"
  "$repo/infra/ci/test-core.sh" -q
}

tests() { # [i/N]: частина i з N; без аргументу — весь набір і звіт покриття
  cd "$repo/app"

  step "Unit + BDD (справжній Postgres) + покриття (рядки+гілки, поріг 80%)${1:+: частина $1}"
  local shard=()
  if [ -n "${1:-}" ]; then
    mkdir -p "$coverage_parts"
    export COVERAGE_FILE="$coverage_parts/coverage.${1%/*}-of-${1#*/}"
    export PYTHONPATH="$repo/infra/ci${PYTHONPATH:+:$PYTHONPATH}"
    shard=(-p ci_shard --shard="$1")
  else
    uv run coverage erase
  fi
  uv run coverage run -m pytest -q ${shard[@]+"${shard[@]}"}
  if [ -z "${1:-}" ]; then
    uv run coverage report
  fi
}

coverage_total() {
  cd "$repo/app"

  step "Покриття всіх частин pytest разом (рядки+гілки, поріг 80%)"
  local files=("$coverage_parts"/coverage.*-of-*)
  [ -f "${files[0]}" ] || fail "нема жодного файлу покриття в $coverage_parts"
  local total="${files[0]##*-of-}" i
  # Частина без файлу мовчки занизила б покриття, тому потрібні всі.
  for ((i = 1; i <= total; i++)); do
    [ -f "$coverage_parts/coverage.$i-of-$total" ] || fail "нема покриття частини $i з $total"
  done
  [ "${#files[@]}" -eq "$total" ] || fail "зайві файли покриття в $coverage_parts"
  uv run coverage combine --keep "${files[@]}"
  uv run coverage report
}

web() {
  cd "$repo"

  step "web: залежності (строго за package-lock.json)"
  npm --prefix web ci --no-audit --no-fund

  step "web: типи, лінт, тести"
  npm --prefix web run typecheck
  npm --prefix web run lint
  npm --prefix web test

  step "web: збірка борди"
  npm --prefix web run build
}

red_check() {
  cd "$repo"

  step "red-check: тести PR були червоними до коду (лише pull_request)"
  uv run --no-project python infra/ci/red_check.py
}

release() {
  cd "$repo"

  step "реліз: архів, його вміст, встановлення без мережі, slate install і юніти systemd"
  rm -rf "$repo/dist"
  infra/release/bundle.sh 0.0.0
  infra/release/check-bundle.sh dist/slate-server-0.0.0-linux-amd64.tar.gz
  infra/release/check-install.sh dist/slate-server-0.0.0-linux-amd64.tar.gz
  infra/release/check-units.sh dist/slate-server-0.0.0-linux-amd64.tar.gz

  step "infra: compose-конфіг валідний"
  # Placeholder лише для інтерполяції: справжній пароль — в infra/.env, у CI він не потрібен.
  SLATE_DB_PASSWORD=ci-config-check docker compose -f infra/compose.yaml config -q

  step "infra: образ app збирається"
  docker build -q -f infra/docker/app.Dockerfile -t slate-app:ci .
}

compose_e2e() { # <команда compose…>
  docker compose -p slate-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml --env-file infra/e2e.env "$@"
}

e2e() { # [i/N]: файли частини i з N; без аргументу — всі
  cd "$repo"

  local specs=() list spec
  if [ -n "${1:-}" ]; then
    list="$(python3 infra/ci/e2e_shard.py "$1")"
    while IFS= read -r spec; do specs+=("$spec"); done <<<"$list"
  fi
  trap 'compose_e2e down -v >/dev/null 2>&1 || true' EXIT

  step "E2E: залежності й типи"
  npm --prefix e2e ci --no-audit --no-fund
  npm --prefix e2e run typecheck

  step "E2E: стек піднято й тести Playwright${1:+: частина $1}"
  compose_e2e up -d --build --wait
  (cd e2e && npx playwright test ${specs[@]+"${specs[@]}"})
  compose_e2e down -v
}

case "${1:-all}" in
  all)
    app_deps
    lint
    tests
    web
    red_check
    release
    e2e
    printf '\n\033[1;32m✔ CI пройдено\033[0m\n'
    ;;
  lint) app_deps; lint ;;
  tests) app_deps; tests "${2:-}" ;;
  coverage) app_deps; coverage_total ;;
  web) web ;;
  red-check) red_check ;;
  release) release ;;
  e2e) e2e "${2:-}" ;;
  *) fail "невідома частина '$1': lint | tests [i/N] | coverage | web | red-check | release | e2e [i/N]" ;;
esac
