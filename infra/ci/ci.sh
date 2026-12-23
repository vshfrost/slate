#!/usr/bin/env bash
# Повний CI-прогін. Той самий скрипт запускається локально і в GitHub Actions.
# Секретів не потребує; потрібні uv, Docker і Linux x86_64.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"

step() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }

cd "$repo/app"

step "app: залежності (строго за uv.lock)"
uv sync --locked

step "app: ruff lint + format"
uv run ruff check .
uv run ruff format --check .

step "app: mypy --strict"
uv run mypy

step "lint-imports: межі шарів"
uv run lint-imports

step "Unit: core-only тести (без інфраструктурних пакетів)"
"$repo/infra/ci/test-core.sh" -q

step "Unit + BDD (справжній Postgres) + покриття (рядки+гілки, поріг 80%)"
uv run coverage erase
uv run coverage run -m pytest -q
uv run coverage report

cd "$repo"

step "web: залежності (строго за package-lock.json)"
npm --prefix web ci --no-audit --no-fund

step "web: типи, лінт, тести"
npm --prefix web run typecheck
npm --prefix web run lint
npm --prefix web test

step "web: збірка борди"
npm --prefix web run build

step "red-check: тести PR були червоними до коду (лише pull_request)"
uv run --no-project python infra/ci/red_check.py

step "реліз: архів, його вміст, встановлення без мережі, slate install і юніти systemd"
rm -rf "$repo/dist"
infra/release/bundle.sh 0.0.0
infra/release/check-bundle.sh dist/slate-server-0.0.0-linux-amd64.tar.gz
infra/release/check-install.sh dist/slate-server-0.0.0-linux-amd64.tar.gz
infra/release/check-units.sh dist/slate-server-0.0.0-linux-amd64.tar.gz

step "infra: compose-конфіг валідний"
# Placeholder лише для інтерполяції: справжній пароль — в infra/.env, у CI він не потрібен.
SLATE_DB_PASSWORD=ci-config-check SLATE_CHAT_TOKEN=ci-config-check SLATE_NOTIFICATOR_URL=http://notificator:8781 \
  SLATE_NOTIFICATOR_TOKEN=ci-config-check SLATE_CHAT_CALLBACK_URL=http://app:8000/chat/action \
  docker compose -f infra/compose.yaml config -q

step "infra: образ app збирається"
docker build -q -f infra/docker/app.Dockerfile -t slate-app:ci .

# E2E проходить двічі, по разу на кожен канал чату. Спершу telegram: йому не потрібні ні notificator, ні його код.
e2e() { # <канал> <команда compose…>
  local channel=$1
  shift
  docker compose -p slate-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml -f "infra/compose.e2e.$channel.yaml" \
    --env-file infra/e2e.env "$@"
}
trap 'e2e "${channel:-telegram}" down -v >/dev/null 2>&1 || true' EXIT

e2e_run() { # <канал>
  channel=$1
  step "E2E ($channel): стек піднято й тести Playwright"
  e2e "$channel" up -d --build --wait
  (cd e2e && SLATE_E2E_CHANNEL="$channel" npx playwright test)
  e2e "$channel" down -v
}

step "E2E: залежності й типи"
npm --prefix e2e ci --no-audit --no-fund
npm --prefix e2e run typecheck

(unset NOTIFICATOR_SRC && e2e_run telegram)

# Канал notificator піднімає справжній notificator: його код — у репо vshfrost/notificator (приватне),
# каталог із ним задає NOTIFICATOR_SRC.
export NOTIFICATOR_SRC="${NOTIFICATOR_SRC:-$repo/../notificator}"
[ -d "$NOTIFICATOR_SRC/notificator" ] || { echo "нема коду notificator у $NOTIFICATOR_SRC: задай NOTIFICATOR_SRC" >&2; exit 1; }
e2e_run notificator

printf '\n\033[1;32m✔ CI пройдено\033[0m\n'
