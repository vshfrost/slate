# Веб-борда

Каркас борди: за адресою slate одразу відкривається стіна тайтлів із меню праворуч, без входу. Тема й спільні компоненти (Liquid Archive) — нижче, вміст розділів — окремі задачі; поведінка й токени макета — [web-board/README.md](web-board/README.md).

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
- Меню — смуга 82 px праворуч, лише іконки; на дзвіночку лічильник нових (`<Menu unread={n} />`, понад 99 — «99+», джерела числа ще нема). Меню видно завжди. Пункти — `button` чи `a` з доступною назвою (`aria-label`): «Пошук», «Додати роздачу», «Лист очікування», «Сповіщення», «Кабінет». Пошук відкриває [вікно пошуку](#пошук-у-мережі), плюс — [додавання `.torrent`](#файл-torrent); сповіщення поки відкривають заглушку-вікно.

## Дані й стани розділу

Розділ читає JSON з API за тією ж адресою (`web/src/api.ts`):

| Розділ | Запит |
|---|---|
| стіна | `GET /board/titles` |
| тайтл | `GET /board/titles/<id>` (повна картка, нижче); `GET /board/titles/<id>/play?release=<id роздачі>` — «Відтворити» |
| пошук | `GET /board/searches/<id>` (свій екран, нижче) |
| лист очікування | `GET /board/waitlist` |
| кабінет | `GET /board/account` |
| налаштування (форма) | `GET` і `PUT /board/settings` |

- 404 чи порожня відповідь (`[]`, `{}`, `null`) — «Тут поки нічого немає».
- Мережа чи відповідь не 2xx — повідомлення «Не вдалося завантажити» з кнопкою «Повторити».
- `GET /board/titles` — стіна (розділ «Стіна» нижче); `/board/titles/<id>` — [повна картка](#повна-картка); `/board/searches` — пошук ([search.md](search.md#пошук-з-борди)). `/board/account` — кабінет (нижче). Решти `/board/*` ще нема: їх додають задачі з вмістом розділів, до того ці розділи порожні.

## Стіна

Головний екран `/` — постери всього, що є в slate. Код: `web/src/Wall.tsx`, стилі `.wall*` у `styles.css`; API — `application/board/wall.py` і `infrastructure/http/board_titles.py`.

`GET /board/titles?limit=48&offset=0` (`limit` 1–200, `offset` ≥ 0; хибне — 422):

```json
{"items": [{"id": "…", "title": "Дюна", "year": 2021, "poster": "/works/<id>/poster?size=small",
            "available": true, "downloading": null, "watched": false}],
 "total": 120, "unavailable": ["torrserver"]}
```

Що на стіні (один тайтл — одна картка, незалежно від кількості додавань, роздач і сезонів):

- усі додавання з журналу, переглянуте з Jellyfin ([played.md](played.md)), торенти TorrServer і qBittorrent, яких нема в журналі. Тимчасовий торент перевірки (`slate-check`) і чужі категорії qBittorrent не показуються, лист очікування — теж.
- Картка — твір (`works`): додавання й перегляди одного твору зливаються. Без твору картку впізнають за назвою без літер-розділників; з назвою роздачі (`Severance.S01.1080p`) береться лише початок до року, сезону чи якості (`domain/works/release_head.py`). Назва, що збіглася з твором, приєднується до нього.
- Порядок: новіші першими за часом додавання (без нього — перегляду). Торенти поза журналом дати не мають і стоять першими.
- Значки: `available` — торент є в TorrServer чи докачаний у qBittorrent; `downloading` — найменший відсоток серед роздач тайтла, що качаються (0–99); `watched` — є запис переглянутого. Можуть бути всі разом.
- `poster` — мала копія slate лише коли вона збережена; інакше `null`, і борда малює «Без постера».
- Недоступний TorrServer чи qBittorrent не ламає відповідь: його назва (`torrserver`, `qbittorrent`) у `unavailable`, а борда над стіною каже, який значок може бути неточним.

Вигляд — з [web-board/README.md](web-board/README.md): постери 2:3 без проміжків, 6 колонок від 1024 px, 8 від 1101 px; у спокої холодний дуотон, наведення чи фокус повертають колір, збільшують до 1,075 і показують лише назву; значки внизу ліворуч зникають при наведенні, але лишаються доступним ім'ям картки.

Підвантаження: `IntersectionObserver` стежить за нижнім краєм і просить наступні 48; збій частини лишає наявне й показує «Повторити». Картка стіни — `Link` на `/title/<id>`; клік розгортає постер у [повну картку](#повна-картка). Стіна лишається змонтованою під карткою (`inert`), тож позиція прокрутки й підвантажені постери не губляться.

## Повна картка

Код — `web/src/title/` (`TitlePage`, `FileTab`, `HistoryTab`, `format.ts`) і `web/src/transition.ts`; API — `application/board/title.py`, `infrastructure/http/board_titles.py`.

`GET /board/titles/<id>`: `id` — той самий, що на стіні (id твору чи `t-…` для тайтла без твору); невідомий — 404. Тайтл і стан (`available`, `downloading`, `watched`, `unavailable`) беруться так само, як на стіні.

```json
{"id": "…", "title": "Дюна", "year": 2021, "poster": "/works/<id>/poster", "available": true, "downloading": null,
 "watched": false, "origin": "slate", "unavailable": [],
 "releases": [{"id": "<hash>", "name": "…", "quality": "2160p", "audio_languages": ["UA", "EN"],
               "video": {"codec": "hevc", "width": 3840, "height": 2160, "hdr": "HDR10", "frame_rate": 23.976, "bitrate": 45000000},
               "audio": [{"language": "EN", "codec": "truehd", "channels": 8, "bitrate": null, "title": null, "spatial": "Dolby Atmos"}],
               "subtitles": [], "duration": 9300, "size": 58000000000, "release_name": "…", "tracker": "Toloka", "hash": "…",
               "seeders": 12, "leechers": 3, "advice": "…", "check": "…", "peak_mbps": 41.5, "average_mbps": 35.2,
               "download_seconds": 5400, "download_complete": true, "remux": "clean"}],
 "history": [{"at": "2026-01-01T12:00:00Z", "who": "Влад", "channel": "board", "method": "stream"}],
 "info_url": "https://www.themoviedb.org/movie/438631?language=uk-UA"}
```

- **Невідоме — `null`, порожній перелік — `[]`**: борда пише «невідомо» і «немає». Нуль лишається нулем лише там, де його справді виміряно (`seeders: 0`).
- **Роздача — один hash.** Повторні додавання не множать роздачі, а додають рядки `history`; дані файлу беруться з найновішого додавання. Роздачі — найновіші першими; торенти поза журналом мають лише hash і назву з TorrServer чи qBittorrent, решта `null`.
- `origin`: `slate` — є додавання; `outside` — торент є, додавань нема; `watched` — лише перегляд, роздач нема. В останніх двох історія порожня, і вкладка «Історія» каже, чому.
- `poster` — повна копія slate (`/works/<id>/poster`), без неї `null`. `history[].who` — ім'я з чату чи `null`; `channel` — `board`, `telegram`, `notificator` чи `null`; `method` — `stream` чи `download`.
- `remux`: `done`, `clean`, `skipped`, `failed`; борда пише «готово», «не потрібен», «пропущено: кілька відеофайлів», «помилка».

### «Інформація» і «Відтворити»

Код — `web/src/title/PlayActions.tsx`, `application/board/play.py`, `infrastructure/media/jellyfin_playback.py`. Усі зовнішні посилання — `target="_blank" rel="noopener noreferrer"`.

- **«Інформація»** — `info_url` з картки: `https://www.themoviedb.org/movie|tv/<id>?language=uk-UA`, а без id твору (чи без твору) — `https://www.themoviedb.org/search?query=<назва>&language=uk-UA` (`domain/works/links.py`). Ключ TMDB не потрібен.
- **«Відтворити»** — `GET /board/titles/<id>/play?release=<id роздачі>` (невідомий тайтл чи роздача — 404). Борда питає його одразу, як вибрано роздачу (не по кліку: перехід у нову вкладку після очікування браузер вважав би небажаним вікном).

```json
{"state": "ready", "url": "http://<хост борди>:8096/web/#/details?id=<id>", "transcode": "yes",
 "reasons": ["браузер не вміє відео цього кодека"]}
```

| `state` | Що | Кнопка |
|---|---|---|
| `ready` | Jellyfin бачить тайтл; `url` — сторінка тайтла (відтворення людина запускає там, [jellyfin-play.md](jellyfin-play.md)) | активна |
| `not_on_tv` | тайтла вже нема на телевізорі (`available: false`); Jellyfin не питаємо | «Уже немає на телевізорі» |
| `not_seen` | Jellyfin не знайшов предмет цієї роздачі (ще не просканував) | «Jellyfin ще не бачить файл» |
| `jellyfin_down` | Jellyfin не відповів чи нема ключа | «Jellyfin не відповідає» |

- **Адреса Jellyfin у `url`** — хост, за яким людина відкрила борду, і порт із `SLATE_JELLYFIN_URL` (типово 8096): `SLATE_JELLYFIN_URL` — адреса для процесу slate, у браузері людини вона може не працювати. Jellyfin на іншому хості чи за проксі — окремого налаштування поки нема.
- **Предмет Jellyfin** шукається за роздачею: джерело `.strm` у `MediaSources[].Path` містить `link=<hash>&`; фільм → його id, серія → id серіалу в посиланні й серія для перевірки. Не знайшов — за `ProviderIds.Tmdb` твору (серіал — перша серія). Список `Items` береться цілком, по 500: на великій бібліотеці це кілька запитів на кожне відкриття картки. Скачаний файл без `.strm` знаходиться лише за id TMDB твору.
- **`transcode`**: `no` — `PlaybackInfo` з профілем Chromium каже `DirectPlay`/`DirectStream`; `yes` — потрібне, `reasons` — з `TranscodeReasons` перекладені (`domain/releases/transcode.py`); `unknown` — перевірити не вдалося (Jellyfin не відповів на `PlaybackInfo`, нема користувача чи серії). Відповідь чесна лише для Chromium ([jellyfin-play.md](jellyfin-play.md)).
- **Попап** при `yes` («Потрібне перекодування» з причинами) і `unknown` («Не вдалося перевірити формат»): «Усе одно відкрити» — те саме посилання в новій вкладці, «Скасувати» закриває. При `no` — одразу перехід за посиланням, без попапа.

Вигляд і поведінка — з [web-board/README.md](web-board/README.md): картка на весь екран без смуги меню, вміст до 1150 px, постер 38% і проміжок 6%. Праворуч назва, рік, якість і мови аудіо вибраної роздачі, значки стану, перемикач роздач і вкладки «Файл» та «Історія» (вкладку «Нотатка» додасть SL-106).

- **Перемикач роздач** — група кнопок `role="group"` «Роздача» з `aria-pressed`; є лише коли роздач більше однієї. Вибір міняє вкладку «Файл», якість і мови в шапці та роздачу, яку відтворює «Відтворити». Історія спільна для всього тайтла.
- **Відкриття й повернення.** `openCard` і `closeCard` (`transition.ts`) запускають `document.startViewTransition`: постер стіни й постер картки мають спільне ім'я `title-poster` (атрибут `data-vt="poster"`, CSS `[data-vt="poster"]`), 650 мс, `cubic-bezier(.19,.85,.22,1)`. Ім'я мусить мати рівно один елемент у знімку, тож з постера стіни його знімають у `update` до навігації, а на поверненні ставлять після неї й знімають по `finished`. Дані картки вантажаться до старту `update` (`title/preload.ts`, не довше 1,5 с): `TitlePage` бере їх без «Завантаження…», тож у новому знімку постер картки вже є; не встигли — картка відкривається й вантажиться сама. Нема `startViewTransition` чи ввімкнено `prefers-reduced-motion` — картка відкривається й закривається одразу. Escape й «Закрити» закривають картку; фокус повертається на постер, з якого відкрили. Клік із Ctrl, Shift чи середня кнопка лишаються браузеру.
- **Навігація.** `flushSync` у `navigate` працює лише з `RouterProvider` із `react-router/dom` (`main.tsx`): без нього оновлення не синхронне, і перехід знімає старий екран. Тести теж беруть `RouterProvider` із `react-router/dom`: з `react-router` він лише попереджає, і стан у мить знімка не перевірити.
- `/title/<id>` напряму відкриває ту саму картку без переходу й без запиту стіни; «Закрити» веде на `/`. Назад кнопкою браузера — без переходу.
- Тести: BDD `board_title.feature` (API), `web/tests/title-card.test.tsx` (перемикач, вкладки, «невідомо» і «немає»), `web/tests/title-open.test.tsx` (відкриття, повернення, зменшення руху; `document.startViewTransition` підмінено, 650 мс і крива — із `styles.css`).

## Пошук у мережі

Код — `web/src/search/`. Лупа в меню відкриває вікно «Пошук» (`SearchPanel`): поле «Що шукати» і «Знайти в мережі»; Enter робить те саме, порожнє поле кнопку вимикає.
Саме введення тексту нічого не питає в мережі: `POST /board/searches` іде лише кнопкою чи Enter, далі борда переходить на `/search/<id>`.

- `SearchPage` читає `GET /board/searches/<id>` і, доки `status` — `searching` чи `checking`, повторює запит раз на 2 с (`POLL_MS`); готовий пошук не опитується. 404 — «Пошук застарів або не знайдений. Повтори пошук.» (на відміну від решти розділів, а не «Тут поки нічого немає»).
- `Results`: «Перевірено N зі M» зі смугою, підказка «Уже на телевізорі», групи за мовами, «Найкраще для скачування» (одна, окремо від груп, якщо її там нема), «Інші варіанти» (згорнуті), «Чекати». Відзнака, попередження й «Є … · потрібно … · розмір» — у `RowItem`; невідоме число пишеться «невідомо».
- Дія рядка (`stream`, `download`, `ask`) шле `POST /board/searches/<id>/rows/<n>`; `ask` чи відповідь `needs_confirmation` відкривають питання «Стрімити, скачати чи ні?». Роздача, яку вже додано (`added`), кнопки дії не має.
- «Чекати» (`Wait`) питає «Це той фільм?» чи дає вибрати з варіантів і лише потім додає в лист очікування.
- Тести — `web/tests/search.test.tsx`, мережа підмінена (`fetch`).

## Кабінет

Код — `web/src/account/`, API — `GET /board/account`, `/board/prowlarr/access` і `/board/qbittorrent/access` (`app/infrastructure/http/board_account.py`, `board_prowlarr.py`, `board_qbittorrent.py`, `application/account/desk.py`). Налаштування «Пошук і перегляд» правляться формою ([нижче](#налаштування-пошуку-й-перегляду)); решта кабінету лише для перегляду.

| Що | Звідки |
|---|---|
| версія slate | `SLATE_VERSION`/встановлений реліз, `dev` без релізу |
| «Сервіси» | Jellyfin і TorrServer з описом, `target="_blank"`. Адреса — хост, за яким людину відкрито slate (`Host`), і порт із `SLATE_JELLYFIN_URL` / `SLATE_TORRSERVER_URL`. Адреси самої борди нема |
| Prowlarr | третя картка «Сервісів», але кнопка, а не посилання: відкриває вкладку, просить доступ і тримає його сигналом, поки вкладка відкрита ([prowlarr-board.md](prowlarr-board.md)). `prowlarr: {available, command}` у відповіді: `available: false` — картка без кнопки з командою `slate prowlarr` |
| qBittorrent | четверта картка «Сервісів», теж кнопка: той самий доступ із сигналом, але відкрито лише чергу, паузу, продовження й обмеження швидкості, налаштування й плагіни пошуку закриті сервером ([qbittorrent-board.md](qbittorrent-board.md)). `qbittorrent: {available, command}` у відповіді: `available: false` — картка без кнопки з командою `slate setup qbittorrent` |
| «Місце на диску» | `used_bytes` — скачування категорії `slate` у qBittorrent (магнет без метаданих — розмір з історії, як у [скачуванні](download.md)); `limit_bytes` — `SLATE_DOWNLOAD_LIMIT_GB`; `available_bytes` — менше з «межа мінус зайняте (не менше 0)» і вільного на диску, вільне невідоме → лише залишок межі |
| Telegram | свій бот (`SLATE_CHAT_CHANNEL=telegram`): `getMe` і `getChat` дають бота й назву групи. Інакше (канал не вибрано чи notificator) — «Не підключено» і команда `slate setup telegram` |
| «Пошук і перегляд» | чинні [налаштування з бази](setup.md): вимкнені трекери, час листа й серій, часовий пояс, ремукс, перетворення Dolby Vision; кнопка «Редагувати» відкриває форму |

- Збій сервісу не закриває кабінет: відповідь 200, частина сервісу `null` (`disk`) чи без назв (`telegram.group`/`bot`), у `problems` — `{service, text}` (qBittorrent, Telegram), на борді вони в блоці `role="alert"` угорі, а місце й назви читаються «невідоме»/«невідомо». Не відповів сам slate — звичайна помилка розділу з «Повторити».
- У відповідях API токенів, ключів і паролів нема: кожне поле названо явно, налаштування середовища цілком не віддаються. Нове поле додавай, лише переконавшись, що воно не секрет; тест «Токенів, ключів і паролів нема у відповіді» (`board_account.feature`) стереже це.
- Тести — BDD `board_account.feature` (API з фейками qBittorrent і Telegram Bot API), `web/tests/account.test.tsx`, `prowlarr.test.tsx` і `qbittorrent.test.tsx`. Доступ до обох сервісів — один код `web/src/access/ServiceAccess.tsx`, у кожного свій стан.

## Налаштування пошуку й перегляду

Код — `web/src/account/SettingsForm.tsx`, `settingsApi.ts`; API — `app/infrastructure/http/board_settings.py`, `application/settings/board.py`. Налаштування спільні для всіх і діють без перезапуску ([setup.md](setup.md#налаштування-в-базі)); решта борд бачить нові значення, коли відкриває кабінет чи форму.

«Редагувати» щоразу читає `GET /board/settings` (а не значення, з якими відкрито кабінет) і відкриває вікно з формою:

```json
{"revision": "9f2c1a4b7d3e5a60",
 "settings": {"disabled_trackers": ["Rutracker"], "wait_times": ["09:00", "18:00"], "series_times": ["09:00", "18:00"],
              "timezone": "Europe/Kyiv", "remux": true, "remux_dv": false},
 "trackers": ["Rutracker", "Toloka"]}
```

- `trackers` — назви увімкнених трекерів Prowlarr (`GET /api/v1/indexer`) разом із вимкненими в slate, яких Prowlarr уже не віддає. Форма показує прапорці, у базу йдуть **вимкнені** (`disabled_trackers`). `null` — Prowlarr не відповів: форма каже про це, трекери не показує й не надсилає, решту зберегти можна.
- «Зберегти» — `PUT /board/settings` з `revision` і всіма шістьма полями (`disabled_trackers` необов'язкове). Відповідь — той самий вигляд, що в `GET`; кабінет показує нові значення, вікно закривається. «Скасувати» чи Escape нічого не надсилають.
- Перевірка однакова в формі й на сервері; відмова — 422 з `field_errors`, пояснення біля поля, нічого не збережено (усе або нічого): жодного ввімкненого трекера (`disabled_trackers`), час не `ГГ:ХХ`, не два часи чи вони однакові (`wait_times`, `series_times`), невідома зона (`timezone`), ремукс вимкнено, а перетворення Dolby Vision ввімкнено (`remux_dv`). Трекери при мовчазному Prowlarr змінити не можна: 422 `disabled_trackers`.
- Ремукс вимкнено → прапорець Dolby Vision недоступний і знятий, на сервер іде `remux_dv: false`.
- `revision` — відбиток шести значень. `PUT` зі застарілим відбитком — 409 `settings_changed`, нічого не записано: форма перечитує значення, показує їх із поясненням і зберігає ще раз з новою ревізією. Перевірка й запис — у одній транзакції під `pg_advisory_xact_lock`, тож двоє одночасних збережень не перетруться. Записуються лише змінені значення, тож час розкладу не зсувається, коли людина не чіпала його.
- Тести — BDD `board_settings.feature` (API, фейк Prowlarr), `web/tests/settings.test.tsx` (форма, `fetch` підмінено).

## Файл .torrent

Код — `web/src/torrent/`. `AddTorrent` змонтований у меню завжди: слухає `dragenter`/`dragover`/`dragleave`/`drop` на `window` і реагує лише на перетягування файлів (`types` має `Files`). Плюс відкриває те саме скляне вікно «Додати роздачу» з «Вибрати файл» (прихований `input type=file`, підпис «Файл .torrent»).

- Поки файл приймають — вікно й `Edge`: замкнений SVG-контур по краю екрана (`data-testid="edge"`). Хвилю малює `contour()`; зі зменшенням руху (`matchMedia`) контур малюється раз і стоїть, бо CSS анімацію з JS не вимикає.
- Файл (будь-де на сторінці чи з кнопки) → `TorrentWindow`: `POST /torrent-files` з файлом у тілі, далі `GET /torrent-files/<id>` раз на 1,5 с, доки етап `connecting`/`measuring`/`reading` (чи `auto` чекає поради). Кілька файлів — береться перший, про решту сказано. Файл більший за 10 МБ відхиляється без надсилання; відмови сервера (422) показуються його текстом у вікні «Не вдалося відкрити».
- Вікно: назва, розмір, список файлів, твір, місце на диску («Не влізе на диск — скачати не можна» вимикає «Скачати»), `owned` («✅ вже на стрімі»), три етапи заміру, порада з причиною (`why`). Кнопки «Стрімити», «Скачати», «Виріши за мене» активні від початку; рекомендована за порадою має `data-recommended="true"`. Поради нема (`unmeasured`, `failed`, «не брати», «мало даних») — нічого не підсвічено, вибір лишається.
- «Інший твір» — поле «Назва твору» (`GET …/works?query=`) і вибір (`PUT …/work`); спершу показано `options` з відповіді.
- Закрите вікно без вибору нічого не додає: на сервер іде лише `choice`, коли людина вибрала.
- Тести — `web/tests/torrent-window.test.tsx` (вибір і стани), `web/tests/torrent-advice.test.tsx` (порада й помилки), спільне — `web/tests/support/torrent.tsx`.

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
- Тести фронтенду лежать у `web/tests/`; мережа в них підмінена (`fetch`), а `IntersectionObserver` у `setup.ts` порожній — стіна `tests/wall.test.tsx` ставить свій. API стіни — BDD `board_wall.feature`. Віддачу борди сервером перевіряють BDD `board_serving.feature` і E2E `e2e/tests/board.spec.ts`.
- Нові залежності `web/` — точні версії, не новіші за 14 днів від релізу (`npm install --save-exact --before=<дата>`).
- Шрифти (Montserrat, Open Sans) — з макета, разом з ліцензіями OFL у `web/public/fonts/`.

## Тема й компоненти

Токени (`@theme` у `web/src/styles.css`) беруться з [web-board/README.md](web-board/README.md); додаєш чи міняєш — міняй там і тут разом.

- Стіна й повна картка темні в обох темах системи (`color-scheme: dark`). У світлій темі (`prefers-color-scheme: light`) світлішають лише вікна: `.window` перевизначає `--color-text`, `--color-muted`, `--color-accent`, `--color-danger`, `--color-secondary` (фон значка й доріжки смуги прогресу), `--color-line`. Нові кольори в компонентах бери зі змінних, а не з літералів, інакше вікно у світлій темі втратить контраст (AA).
- Заголовки (`h1`–`h3`, `.font-heading`) — Montserrat 300, решта — Open Sans 320; поля 350 і 16 px, кнопки 450, основа 15 px. Шрифти лежать у `web/public/fonts/` з ліцензіями OFL і віддаються з `/fonts/`; зовнішніх запитів нема, `@import url(...)` і CDN не додавати. `1rem` = 15 px, тож розміри, що мають бути точними (кнопка 44 px, значок 24 px), пиши в px.
- Зменшення руху (`prefers-reduced-motion: reduce`) вимикає анімації, переходи, плавну прокрутку й View Transitions одним правилом наприкінці `styles.css`. Нову анімацію пиши CSS-ом чи Web Animations; Anime.js не додавати. Анімацію з JS (`element.animate`) перед запуском перевіряй `matchMedia("(prefers-reduced-motion: reduce)")`: правило CSS її не вимкне.

Компоненти — `web/src/ui/`:

| Компонент | Що |
|---|---|
| `Window` | скляне вікно: заголовок і «Закрити» вгорі, затемнення позаду; Escape закриває лише верхнє, Tab не виходить за вікно, фокус повертається на елемент, що відкрив. Фокус на відкритті — елемент із `data-autofocus`, інакше перший у вмісті |
| `Button` | `variant`: `primary`, `secondary` (типово), `ghost`, `danger`; `type="button"` типово; від 44 px |
| `Field` | поле з видимим підписом; `error` читається з полем і оголошується (`role="alert"`) |
| `Tabs` | вкладки зі стрілками, Home і End; у фокусі лише вибрана |
| `Badge` | значок стану тайтла: `available`, `downloading` (з `percent`), `watched`, `wishlist`, `found`, `waiting` |
| `Progress` | смуга прогресу, значення обрізається до 0–100 |
| `EmptyState` | порожній стан чи статус (`role="status"`) |
| `NoPoster` | заглушка «Без постера» (напис уже на зображенні) |

- Вікно не більше `min(36rem, 100%)` і з прокруткою всередині, тож на 1024 і 1440 px нічого не виходить за край; нові екрани перевіряй на обох ширинах.
- Усе доступне з клавіатури, фокус видно (контур 2 px акцентом). У тестах `tests/windows.test.tsx` — вікна, фокус, клавіатура й компоненти; `tests/theme.test.ts` читає `styles.css` як текст і стереже токени, шрифти й зменшення руху.
