# slate

Застосунок, яким керують із веб-борди та, за бажанням, із групи Telegram через власний бот. Зовнішні сервіси:
Prowlarr, TorrServer, qBittorrent, Jellyfin.

Зараз є каркас (шари, Postgres, перевірки якості, CI) чат (користувачі з ролями, свій бот Telegram, `/version` — [docs/chat.md](docs/chat.md))
і пошук роздач із чату ([docs/search.md](docs/search.md)). Решта поведінки — в планах.
План робіт — [SL-2 «Каркас slate з hexpy-boilerplate»](https://github.com/vshfrost/slate/issues/3) і задачі довкола нього.
Документація — у [docs/](docs/README.md).

Згенеровано з [hexpy-boilerplate](https://github.com/vshfrost/hexpy-boilerplate) (copier, відповіді в `.copier-answers.yml`).
Оновити каркас до нової версії шаблону: `uvx --from copier==9.18.2 copier update --trust`.

## Архітектура

Гексагональна (ports & adapters), один модульний моноліт. Шари — пакети верхнього рівня в `app/`:

```
app/domain/          сутності, value objects, інваріанти, політики — лише stdlib, без IO
app/application/     use cases, DTO, порти, межа транзакції
app/infrastructure/  адаптери: HTTP, БД, зовнішні сервіси
app/bootstrap/       єдине місце, де все з'єднується (settings, wiring, точки входу)
```

- Залежності лише всередину: `bootstrap → infrastructure → application → domain`. Перевіряє `lint-imports`
  (контракти в `app/pyproject.toml`).
- Оточення читається лише в `bootstrap/settings.py` (префікс `SLATE_`); модульних синглтонів нема.
- Час і ID приходять у domain явними значеннями (порти), не з `now()` чи `uuid4()`.

## Запустити локально

Потрібні [uv](https://docs.astral.sh/uv/) (Python 3.14 він поставить сам) і Docker.

```bash
cp infra/.env.example infra/.env        # впиши SLATE_DB_PASSWORD, налаштування чату (docs/chat.md) й пошуку (docs/search.md)
docker compose -f infra/compose.yaml up -d --build --wait
curl http://127.0.0.1:8000/healthz      # {"status":"ok"}
docker compose -f infra/compose.yaml down
```

У compose окрім `app` працює `worker` (`python -m bootstrap.worker`) — фонові задачі й розклад; рішення — у [docs/architecture.md](docs/architecture.md).

## Перевірки

З кореня репо: `infra/ci/check.sh` — швидка перевірка змінених файлів (≤ ~2 хв). Повний набір (Unit, BDD, `lint-imports`, E2E)
запускає CI на GitHub на кожен PR (`infra/ci/ci.sh`). Тести окремо — у [docs/testing.md](docs/testing.md).

## База даних

PostgreSQL через async SQLAlchemy + psycopg 3. Адреса — `SLATE_DATABASE_URL`
(`postgresql+psycopg://user:password@host:5432/db`); у compose її збирає `infra/.env`.

- ORM-таблиці — у `app/infrastructure/db/<контекст>/tables.py`, від `infrastructure.db.base.Base`.
- Транзакція use case — порт `application/ports/unit_of_work.py`, реалізація `SqlAlchemyUnitOfWork`.
- Міграції — `app/infrastructure/db/migrations/versions/`, нумерація послідовна (`0002_…`), тіло пишеться вручну;
  збіг зі схемою й одну голову перевіряє сценарій BDD `migrations.feature`.
- Застосувати: `cd app && SLATE_DATABASE_URL=… uv run python -m bootstrap.migrate`
  (`alembic upgrade` навмисно не працює: оточення читає лише bootstrap). Контейнер робить це перед стартом.

## Ліцензія

[GPL-3.0](LICENSE) (`GPL-3.0-only`).

This product uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.
