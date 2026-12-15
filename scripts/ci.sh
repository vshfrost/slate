#!/usr/bin/env bash
# Повний CI-прогін. Той самий скрипт запускається локально і в GitHub Actions.
# Секретів не потребує; потрібні uv і Docker.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"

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
"$repo/scripts/test-core.sh" -q

step "Unit + BDD (справжній Postgres) + покриття (рядки+гілки, поріг 80%)"
uv run coverage erase
uv run coverage run -m pytest -q
uv run coverage report

cd "$repo"

step "infra: compose-конфіг валідний"
# Placeholder лише для інтерполяції: справжній пароль — в infra/.env, у CI він не потрібен.
POSTGRES_PASSWORD=ci-config-check docker compose -f infra/compose.yaml config -q

step "infra: образ app збирається"
docker build -q -f infra/docker/app.Dockerfile -t slate-app:ci .

e2e="docker compose -p slate-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml --env-file infra/e2e.env"
trap '$e2e down -v >/dev/null 2>&1 || true' EXIT

step "E2E: залежності й типи"
npm --prefix e2e ci --no-audit --no-fund
npm --prefix e2e run typecheck

step "E2E: стек піднято й тести Playwright"
$e2e up -d --build --wait
(cd e2e && npx playwright test)

printf '\n\033[1;32m✔ CI пройдено\033[0m\n'
