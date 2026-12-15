# Тести

> Розкладка тек і команди нижче — цільові: каркас `app/` і `e2e/` створює SL-2. Поки коду немає, документ — специфікація;
> після SL-2 звір його з кодом (код важливіший) і виправ розбіжності.

Є рівно три види тестів. Інших (integration, contract, transport, composition) не пиши: поведінку адаптерів, HTTP і збереження
перевіряють сценарії BDD і E2E.

| Вид | Інструмент | Що бачить | Чого не робить |
|---|---|---|---|
| Unit | pytest | лише домен | жодного IO: мережа, файли, база, годинник, випадковість |
| BDD | pytest-bdd, `# language: uk` | use case-и на справжньому Postgres | жодної мережі; зовнішні сервіси — фейки з `support/` |
| E2E | Playwright (TypeScript) | повний compose-стек | не мокає код застосунку |

## Що тестуємо → де

| Що перевіряємо | Де |
|---|---|
| Правило домену (інваріант, обчислення, перехід стану) | Unit |
| Use case, ролі й доступи, збереження в базі, черга, розклад | BDD |
| Адаптер зовнішнього сервісу (Prowlarr, TorrServer, qBittorrent, TMDB, Jellyfin) | E2E |
| HTTP-ендпоінти | E2E |
| Шлях «повідомлення в чаті → відповідь» через notificator | E2E |
| MCP з OAuth (екран згоди в браузері) | E2E |
| Межі шарів (`domain` не імпортує `infrastructure` тощо) | `lint-imports` — статична перевірка, не тест |

Сумнів між Unit і BDD → BDD: чистий домен без IO лишається в Unit, усе, що торкається бази чи кількох об'єктів, — у BDD.
Нова поведінка репозиторію чи API — новий рядок сценарію, а не окремий вид тесту.

## Розкладка

```
app/tests/
  unit/         домен без IO
  acceptance/   features/*.feature (# language: uk) і кроки поруч
  support/      фейки зовнішніх сервісів, фікстури (uow_factory, час, ID), помічники сценаріїв
e2e/
  tests/        *.spec.ts
  fakes/        фейкові Telegram, Prowlarr, TorrServer, qBittorrent, TMDB, Jellyfin
  support/      запуск стека, помічники, клієнт MCP
```

## Фейки і детермінізм

- Мокай лише межі: мережу, годинник, випадковість, зовнішні сервіси. Код застосунку не мокай.
- Годинник і генератор ID — фіксовані через фікстури з `app/tests/support/`; `datetime.now()` і `uuid4()` у тестах не викликай.
- Unit: заборона мережі й файлів (autouse-фікстура); у BDD заборона знята лише для з'єднання з Postgres.
- BDD: база справжня (Postgres), не SQLite і не in-memory адаптер. Перед кожним сценарієм таблиці порожні; дані створює крок `Дано`.
- Фейк зовнішнього сервісу — один на сервіс, у `app/tests/support/` (BDD) і `e2e/fakes/` (E2E). Він запам'ятовує виклики й
  віддає їх тесту (`GET /__requests`, `DELETE /__requests`), як `e2e/automation/fake-telegram.mjs` у joboffer.
- E2E: notificator справжній, підмінений лише Telegram Bot API (фейк віддає чергу для `getUpdates` і приймає `sendMessage`).
  Браузер — лише для екрана згоди OAuth; усе інше йде HTTP-запитами й повідомленнями в чат.
- Тест створює власні дані з неповторним ідентифікатором: стек E2E живе між прогонами. Тести не залежать від порядку.
- Очікування в E2E — `expect.poll` / `expect(...).toPass()`, не `sleep`.

## Команди

```bash
# Усі команди — з кореня репо. Unit і BDD (потрібні uv і Docker для Postgres)
uv --directory app sync --locked
uv --directory app run pytest tests/unit
uv --directory app run pytest tests/acceptance
uv --directory app run pytest tests/acceptance/features/search.feature -k "назва сценарію"   # один сценарій
uv --directory app run lint-imports

# E2E; два перші рядки — один раз
npm --prefix e2e ci
(cd e2e && npx playwright install chromium)
docker compose -p slate-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml up -d --build --wait
(cd e2e && npx playwright test)
(cd e2e && npx playwright test tests/search.spec.ts)
docker compose -p slate-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml down -v
```

Локально під час роботи запускай лише тести, яких торкається зміна; повний набір — для CI.

## Test-first

1. Випиши список поведінок: один рядок на поведінку, з крайніми й помилковими випадками. Очікуваний результат неясний → спитай, не виводь його з коду.
2. Перший коміт — `test: <що перевіряється>`: лише тести й заглушки, потрібні для запуску. Кожен тест падає на перевірці (assert), не на імпорті чи налаштуванні.
3. Далі коміти з кодом без змін у тестах. Тест виявився хибним → окремий `test:` коміт з причиною; змінилася очікувана поведінка → спитай.
4. Не послабляй перевірок і не бери очікувані значення з запуску коду; очікування пиши літералами з вимог.
5. У PR: список поведінок, команда й падіння червоного запуску, SHA червоного коміту.

## Приклади

`app/tests/acceptance/features/search.feature`:

```gherkin
# language: uk
Функціонал: Пошук фільму

  Сценарій: Знайдений реліз із сідами потрапляє у відповідь
    Дано Prowlarr знає реліз "Dune" 2021 з 50 сідами
    Коли користувач просить знайти "Dune" 2021
    Тоді у відповіді є реліз "Dune" 2021 з 50 сідами
```

`e2e/tests/search.spec.ts`:

```ts
import { expect, test } from "@playwright/test";
import { chat, fakes, newChatId } from "../support/stack";

test("назва фільму в чаті приводить до пошуку й відповіді", async () => {
  const chatId = newChatId();
  await fakes.prowlarr.release({ title: "Dune", year: 2021, seeders: 50 });
  await chat.say(chatId, "Dune 2021");
  await expect.poll(() => chat.lastReply(chatId)).toContain("Dune");
});
```
