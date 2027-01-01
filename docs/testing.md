# Тести

Є рівно три види тестів. Інших (integration, contract, transport, composition) не пиши: поведінку адаптерів, HTTP і збереження
перевіряють сценарії BDD і E2E.

| Вид | Інструмент | Що бачить | Чого не робить |
|---|---|---|---|
| Unit | pytest; у `web/` — Vitest | лише core: `domain` і `application` без адаптерів; у борді — чиста логіка (формати, розрахунки) | жодного IO: мережа, файли, база, годинник, випадковість; у `web/` не рендерить |
| BDD | pytest-bdd, `# language: uk` | use case-и, збирання застосунку й міграції на справжньому Postgres | мережа заборонена, крім Postgres; зовнішні сервіси — фейки з `support/` |
| E2E | Playwright (TypeScript) | чат і API: повний compose-стек; борда: зібрана, у Chromium | не мокає код застосунку (борда: підмінено лише API, у браузері) |

У `web/` є лише unit і Playwright: компонентних тестів (рендер у jsdom) нема, і нових не додавай.

## Що тестуємо → де

| Що змінюю | Тест | Куди файл | Job CI |
|---|---|---|---|
| Правило домену (інваріант, обчислення, перехід стану) | Unit | `app/tests/unit/{domain,application}/test_*.py` | `lint`, `tests` |
| Use case, ролі й доступи, збереження в базі, черга, розклад | BDD | `app/tests/acceptance/`: `features/*.feature` + `test_*.py` | `tests` |
| Міграції, налаштування з оточення, збирання застосунку (`bootstrap`) | BDD | те саме | `tests` |
| Адаптер зовнішнього сервісу (Prowlarr, TorrServer, qBittorrent, Jellyfin) | E2E | `e2e/tests/*.spec.ts` | `e2e` |
| Адаптер свого бота Telegram і `bootstrap.telegram` | BDD з фейковим Bot API, E2E | `app/tests/acceptance/`, `e2e/tests/` | `tests`, `e2e` |
| HTTP-ендпоінти | E2E | `e2e/tests/*.spec.ts` | `e2e` |
| Віддача борди сервером | BDD (`board_serving.feature`), E2E | `app/tests/acceptance/`, `e2e/tests/board.spec.ts` | `tests`, `e2e` |
| Екрани борди: меню, адреси, стани, вигляд ([web.md](web.md)) | Playwright борди | `web/tests/browser/*.spec.ts` | `web-e2e` |
| Формати й розрахунки борди без рендеру | Unit (Vitest) | `web/tests/unit/*.test.ts` | `lint` (крок `web`) |
| Шлях «повідомлення в чаті → відповідь» (свій бот Telegram) | E2E | `e2e/tests/*.spec.ts` | `e2e` |
| MCP з OAuth (екран згоди в браузері) | E2E | `e2e/tests/*.spec.ts` | `e2e` |
| Архів релізу, встановлення з нього, юніти systemd (`infra/release/`) | перевірки-скрипти | `infra/release/check-*.sh` | `release` |
| Межі шарів (`domain` не імпортує `infrastructure` тощо) | `lint-imports` — статична перевірка, не тест | `app/pyproject.toml` | `lint` |

- Бери найдешевший вид тесту, який бачить поведінку. Сумнів між Unit і BDD → BDD: чистий домен без IO лишається в Unit,
  усе, що торкається бази чи кількох об'єктів, — у BDD.
- Нова поведінка репозиторію чи API — новий рядок сценарію, а не окремий вид тесту.
- Новий файл тестів CI бере за іменем (`test_*.py`, `*.spec.ts`, `*.test.ts`): `infra/ci/` і `.github/` для нього не
  міняй.

## Розкладка

```
app/tests/
  unit/         домен без IO
  acceptance/   features/*.feature (# language: uk) і кроки поруч
  support/      фікстури (час, ID, портал для async), заборона IO, фейки зовнішніх сервісів
e2e/
  tests/        *.spec.ts
  support/      адреса стека, помічники
  fakes/        фейкові Telegram, Prowlarr, TorrServer, qBittorrent, Jellyfin, TVmaze, Wikidata
  telegram/     запуск процесів slate проти фейкового Telegram (run.py)
web/tests/
  browser/      Playwright борди: *.spec.ts, помічники в support/
  unit/         Vitest без рендеру: *.test.ts
```

`*.test.tsx` не пиши: Vitest іде в node без DOM, усе з рендером — у Playwright борди.

Стек E2E один — `infra/compose.yaml` + `infra/compose.e2e.yaml`, канал чату — свій бот (`telegram`): API на `127.0.0.1:18000`,
фейкові Telegram, Prowlarr, TorrServer, qBittorrent, Jellyfin, TVmaze і Wikidata на `127.0.0.1:18081`, `18082` і
`18084`–`18088`, Postgres назовні не публікується. Пароль БД, токени й версія збірки для одноразового стека лежать у
`infra/e2e.env` (тестові, не секрети).

Тести чату ділять один чат фейкового Telegram, тому Playwright працює в одному потоці (`workers: 1`), а кожен тест
починає з `telegram.reset()`.

- Звичайний текст у групі бот не читає: пошук — `/find <назва>`, нотатка — відповідь на запитання бота
  (`telegram.say(…, replyTo)`).
- `/find` лише показує список тайтлів, трекерів не питає: пошук стартує після вибору. `searchFor` (`support/chat.ts`) пише
  `/find`, чекає список і натискає першу кнопку («Шукати за текстом», коли каталог тайтла не дав); `askFor` і `pickFirst` — ті самі
  кроки окремо, `titleList` — лише чекає список.
- Фейковий Telegram уміє (помічники — `e2e/support/chat.ts`): повідомлення з іншого чату чи від бота, `getMe`
  (бот `slate_e2e_bot`), меню команд окремо від журналу, повторну віддачу останнього оновлення й збій вибраних методів
  (відмова чи обрив). Збій після тесту знімай (`faults.restore()`), зупинену службу `telegram` запускай (`reader.start()`).
- Процес `app` не дістає фейкового Telegram: подія, яку він шле в чат сам, доходить через повтор доставки.
- Паузи застосунку в стеку E2E коротші за типові (`x-slate-env` у `infra/compose.e2e.yaml`): опитування черги, перевірка
  скачування, повтор доставки, замір швидкості. Стан, який тест бачить лише під час паузи, має її переживати.
- Тест, після якого бот чекає відповіді («Що шукати?», нотатка), відповідає на запитання: інакше за хвилину бот пише
  ще раз, і повідомлення потрапляє в чат наступного тесту.
- Натискай лише кнопку, яку бот справді надіслав (`telegram.press`): дані кнопки лежать у базі.
- Справжній `api.telegram.org` недосяжний: у `worker` і `telegram` адресу підміняє `e2e/telegram/run.py`, у скриптах
  `runInApp` — сам `runInApp`; процес `app` не підмінений, тож `extra_hosts` у накладці веде цю адресу в нікуди.

## Playwright борди

Зібрану борду віддає `vite preview`, API підміняє сам браузер: стек Docker і slate не потрібні.

- Один spec на розділ чи фічу борди: розділ уже має spec — дописуй у нього.
- `test` і `expect` бери з `web/tests/browser/support/test.ts`, не з `@playwright/test`: запит до непідміненого API
  (зокрема постер) обривається й валить тест.
- Зміна додає запит, який борда шле на кожній сторінці (як-от опитування в меню) → дай йому типовий `mockGet` один раз
  у фікстурі `test` (`support/test.ts`); запит кожної картки тайтла — в `openTitle` (`support/title.ts`). Інакше впадуть
  усі spec, що його не підміняють. Тест перекриває типову відповідь своїм `mockGet`: маршрут, доданий пізніше,
  перемагає.
- `GET` підміняй `mockGet(page, шлях, відповідь)`, інші методи — `mockSend(page, метод, шлях, відповідь)`, стіну з
  постерами — `mockWall` (`support/wall.ts`).
- Годинник, кадр і журнал `fetch` («запиту не було») — `stopClock`, `rendered`, `spyFetch`, `spyWrites` і
  `recordFetches` з `support/page.ts`; своїх копій не пиши.
- Тести паралельні (`fullyParallel`) і не залежать від порядку.
- Не чекай справжніх пауз: годинник Playwright (`page.clock`: `install`, `pauseAt`, `runFor`). Із зупиненим годинником
  `requestAnimationFrame` у сторінці теж стоїть.
- Без руху миші вказівник Chromium у куті (0, 0), тобто над першою карткою стіни: вона вже «наведена». Перед перевіркою
  вигляду спокою відведи його (`page.mouse.move`).

```ts
import { expect, test } from "./support/test";
import { mockWall } from "./support/wall";

test("порожня стіна → «Тут поки нічого немає»", async ({ page }) => {
  await mockWall(page, []);
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
});
```

## Фейки і детермінізм

- Мокай лише межі: мережу, годинник, випадковість, зовнішні сервіси. Код застосунку не мокай.
- Годинник і генератор ID — фіксовані через фікстури з `app/tests/support/`; `datetime.now()` і `uuid4()` у тестах не викликай.
- Unit: заборона мережі й файлів (autouse-фікстура). BDD: мережа заборонена, крім з'єднання з Postgres сценарію; файли дозволені (alembic читає міграції). Заборона діє на Python-сокети; драйвер БД (libpq) її не бачить.
- BDD: база справжня (Postgres у testcontainers), не SQLite і не in-memory адаптер. Перед кожним сценарієм таблиці порожні; дані створює крок `Дано`. Де випадкові порти контейнерів недосяжні (rootless-сервер), задай `TEST_POSTGRES_PORT=18432` — фіксований порт.
- Фейк зовнішнього сервісу — один на сервіс, у `app/tests/support/` (BDD) і `e2e/fakes/` (E2E). Він запам'ятовує виклики й
  віддає їх тесту (`GET /__requests`, `DELETE /__requests`), як `e2e/automation/fake-telegram.mjs` у joboffer.
- Новий фейк у `e2e/fakes/` ставить серверу `keepAliveTimeout = 0`: інакше Node закриває з'єднання після простою, і тест випадково падає з «other side closed».
- E2E: читач чату справжній (`bootstrap.telegram`), підмінений лише Telegram Bot API (фейк віддає чергу для `getUpdates` і приймає `sendMessage`).
  Браузер — лише для екрана згоди OAuth; усе інше йде HTTP-запитами й повідомленнями в чат.
- Тест створює власні дані з неповторним ідентифікатором: стек E2E живе між прогонами. Тести не залежать від порядку.
- Очікування в E2E — `expect.poll` / `expect(...).toPass()`, не `sleep`.

## Команди

```bash
# Усі команди — з кореня репо. Unit і BDD (потрібні uv і Docker для Postgres)
uv --directory app sync --locked
uv --directory app run pytest tests/unit
uv --directory app run pytest tests/acceptance
uv --directory app run pytest tests/acceptance/test_migrations.py -k "одну_голову"   # один сценарій (ім'я тесту — з назви сценарію)
infra/ci/test-core.sh   # лише Unit, у чистому venv без FastAPI і решти інфраструктури
uv --directory app run lint-imports

# E2E. Два перші рядки — один раз (chromium потрібен лише тестам із браузером, HTTP-тестам — ні)
npm --prefix e2e ci
(cd e2e && npx playwright install chromium)

e2e="docker compose -p slate-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml --env-file infra/e2e.env"
$e2e up -d --build --wait
(cd e2e && npx playwright test)
(cd e2e && npx playwright test tests/health.spec.ts)
$e2e down -v

# Борда. Два перші рядки — один раз
npm --prefix web ci
(cd web && npx playwright install chromium)
npm --prefix web test                  # Vitest: unit
npm --prefix web run test:browser      # Playwright: сам збирає борду й піднімає vite preview на :4173
(cd web && npx playwright test tests/browser/wall.spec.ts)
```

Локально під час роботи запускай лише тести, яких торкається зміна (`infra/ci/check.sh`); повний набір — для CI на GitHub.
`check.sh` не запускає Playwright (ні борди, ні E2E): змінений spec прожени сам
(`cd web && npx playwright test tests/browser/<x>.spec.ts`; E2E — на піднятому стеку) або напиши в PR, що не запускав.
Змінив лише `.feature` → `check.sh` не запустить і BDD: знайди його файл тестів (`grep -l <x>.feature
app/tests/acceptance/test_*.py`) і прожени `infra/ci/check.sh app/tests/acceptance/test_<y>.py` (з аргументами red-check
пропускається).
**Запусти `infra/ci/check.sh` без аргументів перед першим push**: він виконує й red-check, а до push коміти ще можна
переписати. Спершу закоміть зміни — red-check дивиться на коміти, не на робочу копію. Якщо Postgres для BDD не піднявся,
скрипт падає й називає причину рядком «Postgres для BDD не піднявся».

### CI на GitHub

`infra/ci/ci.sh` без аргументів проганяє все послідовно. `.github/workflows/ci.yml` запускає той самий скрипт паралельними
jobs (`infra/ci/ci.sh <частина>`): по частині на кожен, лише в job-і `lint` їх дві. Нову команду CI додавай у функцію цього скрипта, не в workflow.

- Ціль — увесь CI не довше 2:00.
- Нових job-ів і частин без окремого рішення не додавай. Одночасно зараз стартує до 19 jobs (`coverage` і `ci` чекають
  на інші) — це стеля (рішення власника репо 2027-01-01): зайві ставали б у чергу за лімітом раннерів. Два PR
  одночасно теж можуть чекати на раннери.
- Зміни в `infra/ci/` (зокрема `SECONDS`, `SPLIT`) і `.github/` — окремим PR, не в PR з фічею: їх перевіряє людина.

| Job | Частина | Що перевіряє |
|---|---|---|
| `lint` | `lint`, далі `web` | ruff, mypy, lint-imports, core-only unit; у `web/` — типи, лінт, unit |
| `tests` (6) | `tests i/N` | unit і BDD: поруч дві частини pytest із 12, у кожної свій Postgres; пише покриття |
| `coverage` | `coverage` | покриття всіх 12 частин pytest разом (рядки+гілки), поріг 80% |
| `web-e2e` (4) | `web-e2e i/N` | збірка борди й своя частина тестів Playwright у Chromium, без Docker |
| `red-check` | `red-check` | див. нижче |
| `release` | `release` | архів релізу, встановлення, юніти systemd, compose-конфіг |
| `e2e` (6) | `e2e i/N` | збірка образу app; у кожної частини свій compose-стек і свої файли тестів |
| `ci` | — | обов'язкова перевірка: зелена, лише коли всі jobs вище мають `success` |

- E2E на GitHub кешує шари образу slate в кеші GitHub Actions: поки залежності не змінились, `ffmpeg` і пакети Python у
  лозі збірки — `CACHED`; з порожнім кешем збірка проходить, лише довше. Читають усі частини
  (`infra/compose.e2e.cache.yaml`), пише лише прогін на `main`: його перша частина, після своїх тестів
  (`infra/compose.e2e.cache-write.yaml`). PR і тег релізу кеш лише читають, тож PR, що змінює залежності, збирає образ
  довше, доки його не зіллють.
- Кеш потребує сховища образів containerd: `ci.sh` вмикає його в `/etc/docker/daemon.json` і перезапускає Docker — лише
  на машині GitHub (`RUNNER_ENVIRONMENT=github-hosted`). Адресу й токен кешу крок workflow віддає в оточення `ci.sh`;
  без них збірка звичайна.
- Pull образів стека й збірка на збої повторюються (три спроби); невдалий pull зупиняє job одразу.
- Стек після тестів `ci.sh` на GitHub не зупиняє (машина одноразова); локально прибирає (`down -v`), і після падіння теж.
- Образи стека E2E (`node`, `postgres`, бази `python` і `node` образу slate) беруться з `mirror.gcr.io`, не напряму з
  Docker Hub (анонімний ліміт Amazon ECR Public спільні адреси раннерів вичерпують). Версію змінюєш у `compose.yaml` чи
  `app.Dockerfile` → зміни й у `compose.e2e.yaml`: образ із типовими базами Dockerfile CI не збирає.
- Новий job додай у `needs` job-а `ci`, інакше його падіння не блокує PR.
- Не став `if:` на job: пропущений job для `ci` — провал. Умову тримай у скрипті, як у `red_check.py`.
- Крок `web` у job-і `lint` має `if: ${{ !cancelled() }}`: падіння однієї половини не ховає результат другої.
- Кількість job-ів однієї частини — довжина її `matrix.part` у `ci.yml`; більше ніде її не задавай.
- `tests i/N`: job i запускає поруч два процеси pytest — частини 2i-1 і 2i з 2N, тобто 12 частин на 6 jobs. Лог кожної
  друкується окремим блоком із кодом виходу, коли вона закінчилась; впала хоч одна — job червоний, а останній рядок
  називає, які саме. Поки частина йде, її виводу в лозі нема (і не буде, якщо job зупинить `timeout-minutes`).
- Тести борди ділить сам Playwright (`web-e2e i/N` → `--shard=i/N`): по тестах, а не по файлах, бо `fullyParallel`.
- Новий файл тестів потрапляє в частину сам. pytest ділить `infra/ci/ci_shard.py`, E2E — `infra/ci/e2e_shard.py`: файл
  іде цілим, рівність — за секундами в `SECONDS` кожного. Фіча з помітно повільним новим файлом іде без ваги: напиши
  про це в PR, а `SECONDS` онови окремим PR.
- Виняток — файли зі `SPLIT` у `ci_shard.py` (зараз `test_search.py`): їхні тести розходяться по шматках через один, а
  шматки — по частинах, тож тести такого файлу не мають залежати один від одного.
- Час файлів pytest — наприкінці лога кожної з 12 частин (по два блоки в job-і `tests`). Оновлюючи `SECONDS`, бери
  медіану трьох прогонів і в кожному відніми «найдовший setup» (старт Postgres) від часу його файлу. Поділений файл
  друкується в кількох частинах: його час — сума по них.
- `testMatch`, `testIgnore`, `projects` чи інший `testDir` у `playwright.config.ts` → онови `e2e_shard.py`, інакше він падає.
- Файл тестів не має покладатися на стан від інших файлів: у частині є лише свої, на власній базі чи стеку.

### Red-check

Red-check бачить лише pytest у `app/tests/`; червоний запуск Playwright і Vitest доводиш сам
([Test-first](#test-first)).

Крок `red-check` (`infra/ci/red_check.py`, лише stdlib) є в `infra/ci/ci.sh` (після тестів, на GitHub — окремий job) і в `infra/ci/check.sh` (першим). Сам скрипт діє, лише коли задано `GITHUB_BASE_REF` (у CI — в pull request): без нього пише «пропущено» й виходить з 0. Він бере останній `test:` коміт перед першим не-`test:` комітом PR (червона точка), у тимчасовому `git worktree` проганяє там нові й змінені тести PR і вимагає, щоб нові тести падали лише з `AssertionError` чи `NotImplementedError`. Тест, що пройшов, або падіння з `ImportError`, помилкою збору чи відсутньою фікстурою — CI червоний. Нема `test:` комітів — крок нічого не перевіряє. Потрібна повна історія: checkout job-а `red-check` у `.github/workflows/ci.yml` має `fetch-depth: 0`.

Локально `infra/ci/check.sh` задає `GITHUB_BASE_REF=main` сам; red-check пропускається, коли передано файли аргументами або нема `origin/main`. Провал red-check не спиняє решту перевірок, але скрипт завершується з помилкою. Поки на гілці лише `test:` коміти, red-check проходить на правильних червоних тестах, а крок pytest далі падає — так і має бути, код виходу ненульовий. Окремо: `GITHUB_BASE_REF=main python3 infra/ci/red_check.py`.

## Test-first

1. Випиши список поведінок: один рядок на поведінку, з крайніми й помилковими випадками. Очікуваний результат неясний → спитай, не виводь його з коду.
2. Перший коміт — `test: <що перевіряється>`: лише тести й заглушки, потрібні для запуску. Кожен тест падає на перевірці (assert), не на імпорті чи налаштуванні.
3. Далі коміти з кодом без змін у тестах (що в `test:`, що в коді — див. нижче). Тест виявився хибним → окремий `test:` коміт з причиною; змінилася очікувана поведінка → спитай.
4. Не послабляй перевірок і не бери очікувані значення з запуску коду; очікування пиши літералами з вимог.
5. У PR: список поведінок, команда й падіння червоного запуску, SHA червоного коміту.

Для `web/` і `e2e/` червоний запуск — вручну на червоному коміті, бо red-check їх не бачить:

```bash
(cd web && npx playwright test tests/browser/<x>.spec.ts)   # борда
(cd web && npx vitest run tests/unit/<x>.test.ts)           # unit борди
(cd e2e && npx playwright test tests/<x>.spec.ts)           # E2E, стек піднятий (див. «Команди»)
```

Годиться лише падіння на `expect`. Непідмінений запит до API, помилка імпорту чи збірки — ще не червоний: спершу додай
мок чи заглушку.

### Що йде в `test:` коміт

Перевірку `rules-check` дає хост, у репо її нема: `rules-check --base origin/main` для гілки, `rules-check --pr <URL>` для PR. Вона читає diff кожного `test:` коміту рядок за рядком. Файл поза папками тестів може мати в ньому лише заглушки; будь-яка логіка в ньому — `Rules-check: fail dev 14.4`. Заглушка — лише те, що в таблиці нижче.

Папки тестів: `tests/`, `test/` (лише корінь репо), `**/tests/` (зокрема `app/tests/`) і `e2e/`. Усе в них дозволено без обмежень: тести, фейки, `support/`, `fixtures/`, `conftest.py`, кроки BDD, `.feature`.

Поза цими папками (зокрема в `web/src/`; `web/tests/` — папка тестів) в `test:` коміт іде лише заглушка. Рядки з оголошеннями (поля, константи, `return`, `self.x = x`, псевдоніми, проводка) рахуються лише в `.py`; в інших файлах дозволені лише порожні рядки, коментарі, імпорти, декоратори й сигнатури з порожнім тілом:

| Дозволено | Приклад |
|---|---|
| сигнатура з тілом `raise NotImplementedError`, `...` або `pass` (також багаторядкова) | `def purge(self, *, older_than: datetime) -> int: raise NotImplementedError` |
| поле `name: Type` і `name: Type = <літерал>` | `waitlist_ttl_days: int = 30` |
| константа-літерал: `None`, `True`, `False`, число або вираз із чисел, однорядковий рядок, `()`, `[]`, `{}` | `MAX_ITEMS = 100` |
| `return` і `return` порожнього значення (`None`, `False`, `0`, `""`, `()`, `[]`, `{}`) | `return None` |
| `self.x = x` | `self._clock = clock` |
| імпорти, декоратори, коментарі, порожні рядки | `from datetime import datetime` |
| псевдонім типу: назва з великої літери, праворуч лише імена, рядки, числа, дужки й `\|` | `Maybe = str \| None` |
| проводка заглушки в наявний код: виклик класу чи кроку лише з іменами й літералами, `if x is not None:` | `return Step("x", (A, B), run)` |

Виклик, умова чи будь-який інший вираз — це логіка: у коміт з кодом.

Лише в коміти з кодом (не в `test:`):

- `infra/`: `compose.yaml`, `compose.e2e.yaml`, Dockerfile, `.env.example`, `e2e.env`;
- `infra/ci/ci.sh` (і решта скриптів);
- міграції Alembic;
- `Field(...)` і `mapped_column(...)`;
- збирання в `app/bootstrap/`, зокрема `container.py`;
- тіла методів репозиторіїв і адаптерів.

Нове налаштування й нова таблиця — приклад розбиття:

| Коміт | Нове налаштування `waitlist_ttl_days` | Нова таблиця |
|---|---|---|
| `test:` | сценарій BDD у `app/tests/acceptance/`; у `app/bootstrap/settings.py` лише `waitlist_ttl_days: int = 30` (без `Field`); заглушка `def purge(...)` з `raise NotImplementedError` | сценарії BDD і фейк у `app/tests/support/`; у порті лише сигнатури з `raise NotImplementedError`; без класу таблиці й міграції |
| код | `Field(default=30, ge=1)`, тіло `purge`, рядок у `infra/.env.example`, збирання в `container.py`, опис у `docs/` | клас таблиці з `mapped_column(...)` у `infrastructure/db/<модуль>/tables.py`, міграція `versions/00NN_<назва>.py`, тіла репозиторію |

Після першого `test:` коміту файли в `tests/`, `**/tests/` і `e2e/` (фейки теж) змінює лише новий `test:` коміт із причиною в повідомленні. Коміт з кодом їх не чіпає. `conftest.py`, `fixtures/` і `support/` перевірка лише відзначає, але дотримуйся того самого правила.

### Заголовок і опис PR

- Заголовок: `SL-<K>: <що зроблено>`, де `SL-<K>` — ключ із початку заголовка issue.
- В описі: `Closes #<номер issue>` (номер issue на GitHub, зазвичай не дорівнює `<K>`) і розділи «Проблема», «Що змінено», «Як перевірено».
- Без `Co-Authored-By` та «Generated with» у комітах і описі.

## Приклади

Борда — у розділі [Playwright борди](#playwright-борди).

`app/tests/acceptance/features/board_serving.feature` (кроки — `app/tests/acceptance/test_board_serving.py`):

```gherkin
# language: uk
Функціонал: API slate віддає борду

  Передумова:
    Дано зібрана борда з файлами index.html і assets/app.js

  Сценарій: Корінь віддає борду без входу
    Коли відкривають "/"
    Тоді відповідь 200 типу "text/html"
    І у відповіді є сторінка борди
```

E2E чату (`e2e/tests/<фіча>.spec.ts`):

```ts
import { expect, test } from "@playwright/test";

import { searchFor } from "../support/chat";
import { prowlarr, telegram, uniqueMarker, USER_ID } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

test("назва фільму в чаті приводить до пошуку й відповіді", async () => {
  const query = uniqueMarker("dune");
  await prowlarr.releases(query, [{ title: `${query} 2021 1080p`, seeders: 50, categories: [{ id: 2000 }] }]);
  await searchFor(USER_ID, query); // `/find`, список тайтлів і вибір першого: без вибору пошук не стартує
  await expect.poll(async () => (await telegram.texts()).join()).toContain(`Зрозумів, шукаю ${query}`);
});
```
