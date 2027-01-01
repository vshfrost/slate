#!/usr/bin/env bash
# Повний CI-прогін. Той самий скрипт запускається локально і в GitHub Actions.
#   infra/ci/ci.sh             → усе послідовно
#   infra/ci/ci.sh <частина>   → одна частина; так їх паралельно запускає .github/workflows/ci.yml:
#       lint | tests [i/N] | coverage | web | web-e2e [i/N] | red-check | release | e2e [i/N]
#   (lint і web там — два кроки одного job-а `lint`).
# Секретів не потребує; потрібні uv, Docker і Linux x86_64.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
# Покриття частин pytest з `tests i/N`: coverage.<k>-of-<2N>; їх зводить `coverage`.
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

tests() { # [i/N]: job i з N — поруч частини pytest 2i-1 і 2i з 2N; без аргументу — весь набір і звіт покриття
  cd "$repo/app"

  step "Unit + BDD (справжній Postgres) + покриття (рядки+гілки, поріг 80%)${1:+: job $1}"
  if [ -z "${1:-}" ]; then
    uv run coverage erase
    uv run coverage run -m pytest -q
    uv run coverage report
    return
  fi

  mkdir -p "$coverage_parts"
  export PYTHONPATH="$repo/infra/ci${PYTHONPATH:+:$PYTHONPATH}"
  local total=$((2 * ${1#*/})) last=$((2 * ${1%/*})) logs part
  local pids=()
  logs="$(mktemp -d)"
  # Кожна частина — свій процес pytest зі своїм Postgres і файлом покриття. Лог іде у файл, щоб частини не
  # перемішались. Залежності вже поставив app_deps, тому --no-sync: два процеси не чіпають .venv.
  for part in "$((last - 1))" "$last"; do
    COVERAGE_FILE="$coverage_parts/coverage.$part-of-$total" \
      uv run --no-sync coverage run -m pytest -q -p ci_shard --shard="$part/$total" >"$logs/$part" 2>&1 &
    pids+=("$!")
  done
  # Спершу дочекатися й надрукувати обидві: `|| status=$?` не дає `set -e` обірвати на першій, що впала.
  local i=0 status failed=""
  for part in "$((last - 1))" "$last"; do
    status=0
    wait "${pids[i]}" || status=$?
    i=$((i + 1))
    step "pytest, частина $part/$total: код виходу $status"
    cat "$logs/$part"
    [ "$status" = 0 ] || failed="$failed $part/$total"
  done
  rm -rf "$logs"
  [ -z "$failed" ] || fail "✖ впали частини pytest:$failed"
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

  # Збірку борди перевіряє web-e2e: Playwright збирає її перед тестами.
  step "web: типи, лінт, unit"
  npm --prefix web run typecheck
  npm --prefix web run lint
  npm --prefix web test
}

web_e2e() { # [i/N]: частина i з N (ділить сам Playwright); без аргументу — весь набір
  cd "$repo/web"

  step "web-e2e: залежності (строго за package-lock.json)"
  npm ci --no-audit --no-fund

  # Лише headless-оболонка Chromium тієї збірки, яку задає версія Playwright з lock-файлу. Системні бібліотеки для неї
  # на раннері GitHub уже є, тож apt (`--with-deps`) не потрібен.
  step "web-e2e: Chromium"
  retry npx playwright install --only-shell chromium

  step "web-e2e: збірка борди й тести в браузері${1:+: частина $1}"
  npm run test:browser -- ${1:+"--shard=$1"}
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
  # Сам образ app тут не збирається: з того самого Dockerfile його збирає кожна частина e2e.
  SLATE_DB_PASSWORD=ci-config-check docker compose -f infra/compose.yaml config -q
}

compose_e2e() { # <команда compose…>
  docker compose -p slate-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml --env-file infra/e2e.env "$@"
}

retry() { # <команда…>: три спроби з паузою — реєстр образів інколи відмовляє на мить
  local attempt
  for attempt in 1 2; do
    "$@" && return 0
    echo "спроба $attempt з 3 не вдалася, пауза $((attempt * 5)) с" >&2
    sleep "$((attempt * 5))"
  done
  "$@"
}

# Типовий builder Docker працює з кешем type=gha лише зі сховищем образів containerd: тоді зібраний образ одразу в Docker,
# без вивантаження з окремого BuildKit (docs.docker.com/build/cache/backends/gha). Перезапускає Docker.
containerd_store() {
  local config=/etc/docker/daemon.json current='{}'
  [ ! -s "$config" ] || current="$(sudo cat "$config")"
  jq '.features["containerd-snapshotter"] = true' <<<"$current" | sudo tee "$config" >/dev/null
  sudo systemctl restart docker
  docker info -f '{{ .DriverStatus }}'
}

e2e() { # [i/N]: файли частини i з N; без аргументу — всі
  cd "$repo"

  local specs=() list spec
  if [ -n "${1:-}" ]; then
    list="$(python3 infra/ci/e2e_shard.py "$1")"
    while IFS= read -r spec; do specs+=("$spec"); done <<<"$list"
  fi
  # Машина GitHub одноразова, тож там стек не зупиняється; деінде його прибирає й падіння.
  if [ "${GITHUB_ACTIONS:-}" != true ]; then
    trap 'compose_e2e down -v >/dev/null 2>&1 || true' EXIT
  fi

  # Кеш образу slate — лише на машині GitHub: налаштування Docker на інших машинах не чіпаємо. Адресу й токен кешу
  # дає workflow.
  local cache=()
  if [ "${RUNNER_ENVIRONMENT:-}" = github-hosted ] && [ -n "${ACTIONS_RUNTIME_TOKEN:-}" ]; then
    cache=(-f infra/compose.e2e.cache.yaml)
  fi

  step "E2E: образи стека, залежності й типи тестів (паралельно)"
  local deps_log deps build
  deps_log="$(mktemp)"
  { npm --prefix e2e ci --no-audit --no-fund && npm --prefix e2e run typecheck; } >"$deps_log" 2>&1 &
  deps=$!
  [ -z "${cache[*]-}" ] || containerd_store
  # Імена образів — у лозі: видно, звідки вони.
  compose_e2e config --images | sort -u
  # Збірка йде поруч із pull, в окремій групі процесів (set -m): невдалий pull зупиняє її одразу. Повторюється й
  # вона, бо тягне базові образи.
  set -m
  retry compose_e2e ${cache[@]+"${cache[@]}"} build app </dev/null &
  build=$!
  set +m
  # Усі фейки мають один образ node, тож досить назвати один.
  if ! retry compose_e2e pull --policy missing postgres fake-telegram; then
    kill -- "-$build" 2>/dev/null || true
    fail "E2E: образи postgres і node не завантажились за три спроби (причина вище)"
  fi
  wait "$build" || fail "E2E: образ slate не зібрався за три спроби (причина вище)"
  wait "$deps" || { cat "$deps_log" >&2; fail "E2E: залежності чи типи тестів не пройшли"; }
  cat "$deps_log"

  step "E2E: стек піднято й тести Playwright${1:+: частина $1}"
  compose_e2e up -d --wait
  (cd e2e && npx playwright test ${specs[@]+"${specs[@]}"})
  # Кеш пише лише прогін на main, і в ньому лише перша частина (чи весь набір), після тестів, щоб запис не відсував
  # їх старт. PR і тег релізу його тільки читають: запис їх затримував би, а кеш main вони й так бачать.
  if [ -n "${cache[*]-}" ] && [ "${GITHUB_REF:-}" = refs/heads/main ] && [[ ${1:-1/1} == 1/* ]]; then
    step "E2E: запис кешу образу slate"
    retry compose_e2e "${cache[@]}" -f infra/compose.e2e.cache-write.yaml build app
  fi
  if [ "${GITHUB_ACTIONS:-}" != true ]; then
    compose_e2e down -v
  fi
}

case "${1:-all}" in
  all)
    app_deps
    lint
    tests
    web
    web_e2e
    red_check
    release
    e2e
    printf '\n\033[1;32m✔ CI пройдено\033[0m\n'
    ;;
  lint) app_deps; lint ;;
  tests) app_deps; tests "${2:-}" ;;
  coverage) app_deps; coverage_total ;;
  web) web ;;
  web-e2e) web_e2e "${2:-}" ;;
  red-check) red_check ;;
  release) release ;;
  e2e) e2e "${2:-}" ;;
  *) fail "невідома частина '$1': lint | tests [i/N] | coverage | web | web-e2e [i/N] | red-check | release | e2e [i/N]" ;;
esac
