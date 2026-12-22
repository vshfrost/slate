# Веб-борда

Каркас борди: за адресою slate одразу відкривається сторінка з місцем для стіни тайтлів і меню праворуч, без входу. Вигляд (Liquid Archive) і вміст розділів — окремі задачі; поведінка й токени макета — [web-board/README.md](web-board/README.md).

Код — `web/` (React, TypeScript, Vite, Tailwind, Vitest). Лише комп'ютер, вікно від 1024 px.

## Адреси

| Адреса | Розділ |
|---|---|
| `/` | стіна тайтлів |
| `/title/<id>` | тайтл |
| `/search/<id>` | пошук у мережі |
| `/wait` | лист очікування |
| `/account` | кабінет |

- API віддає на цих адресах один і той самий `index.html` (`app/infrastructure/http/board.py`), тож оновлення сторінки й «Назад» працюють. Невідомий шлях — 404 у єдиному форматі помилок, а на борді — екран «Сторінку не знайдено».
- Додаєш адресу — додай її в `web/src/routes.tsx` **і** в `board_router`.
- `/assets/*` і `/fonts/*` — файли борди. `Host` перевіряє той самий `LanGuard`, що й решту API ([setup.md](setup.md)).
- Борда чекає, що стоїть у корені сайту. Префікс `base_path` (`/slate` за reverse proxy) вона не підтримує.
- Меню праворуч видно завжди. Пункти — `button` чи `a` з доступною назвою (`aria-label`): «Пошук», «Додати роздачу», «Лист очікування», «Сповіщення», «Кабінет». Пошук, додавання й сповіщення поки відкривають заглушку-вікно.

## Дані й стани розділу

Розділ читає JSON з API за тією ж адресою (`web/src/api.ts`):

| Розділ | Запит |
|---|---|
| стіна | `GET /board/titles` |
| тайтл | `GET /board/titles/<id>` |
| пошук | `GET /board/searches/<id>` |
| лист очікування | `GET /board/waitlist` |
| кабінет | `GET /board/account` |

- 404 чи порожня відповідь (`[]`, `{}`, `null`) — «Тут поки нічого немає».
- Мережа чи відповідь не 2xx — повідомлення «Не вдалося завантажити» з кнопкою «Повторити».
- Самих `/board/*` у API ще нема: їх додають задачі з вмістом розділів, до того всі розділи порожні.

## Звідки сервер бере борду

1. `SLATE_WEB_DIR` — тека з `index.html` і `assets/` (для розробки й перевірок).
2. Інакше — `bootstrap/board` поруч із кодом: її кладуть у wheel під час збірки релізу й образу.
3. Нема `index.html` ні там, ні там — slate працює лише як API.

Релізний архів і образ `app` містять уже зібрану борду; на сервері Node не потрібен.

## Запуск і перевірка

Потрібні Node.js 22+ і npm.

```bash
npm --prefix web ci               # залежності строго за package-lock.json
npm --prefix web run dev          # розробка на :5173, запити /board/* йдуть на 127.0.0.1:8000
npm --prefix web run typecheck    # tsc --noEmit
npm --prefix web run lint         # eslint (strictTypeChecked)
npm --prefix web test             # Vitest: меню, адреси, стани розділів
npm --prefix web run build        # tsc і vite build у web/dist
```

- Борда з сервера: `SLATE_WEB_DIR=$PWD/web/dist` і запуск API ([setup.md](setup.md)), далі `http://<адреса slate>:8000/`.
- `infra/ci/check.sh` ганяє типи, лінт і тести, якщо змінено файли в `web/` і стоїть `web/node_modules`. `infra/ci/ci.sh` робить усе: залежності, типи, лінт, тести й збірку, а `infra/release/bundle.sh` збирає борду в архів.
- Тести фронтенду лежать у `web/tests/`; мережа в них підмінена (`fetch`). Віддачу борди сервером перевіряють BDD `board_serving.feature` і E2E `e2e/tests/board.spec.ts`.
- Нові залежності `web/` — точні версії, не новіші за 14 днів від релізу (`npm install --save-exact --before=<дата>`).
- Шрифти (Montserrat, Open Sans) — з макета, разом з ліцензіями OFL у `web/public/fonts/`.
