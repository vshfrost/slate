# qBittorrent через slate

Кнопка «qBittorrent» у кабінеті борди (SL-120) відкриває веб-інтерфейс qBittorrent у новій вкладці без другого входу. Доступ
відкривається, тримається й закривається за тими самими правилами, що для Prowlarr ([prowlarr-board.md](prowlarr-board.md)).
Різниця одна, і вона головна: через борду відкрито не весь qBittorrent, а лише чергу, паузу, продовження й обмеження швидкості.

Чому так: у налаштуваннях qBittorrent можна задати програму, яку він запускає на сервері. Борда без входу, тож налаштування
через неї закриті, а обмеження перевіряє slate на кожному запиті, не лише інтерфейс.

## Що дозволено

Рішення ухвалює `app/application/qbittorrent_board/policy.py` (`is_allowed(метод, шлях)`) до того, як slate входить у
qBittorrent: заборонений запит до qBittorrent не доходить. Відповідь — `403` з текстом «slate не пускає цю дію…».

| Що | Запити |
|---|---|
| Екран і файли | `GET`/`HEAD`: `/`, `/favicon.ico`, `/css/`, `/scripts/`, `/images/`, `/lang/`, `/icons/`, панелі черги `/views/transferlist.html`, `/views/filters.html`, `/views/properties.html`, `/views/propertiesToolbar.html`, вікна швидкості `/downloadlimit.html`, `/uploadlimit.html`, `/speedlimit.html`, `/views/globalspeedlimits.html` |
| Перегляд черги | `GET` чи `POST`: `app/version`, `app/webapiVersion`, `sync/maindata`, `torrents/info`, `torrents/properties`, `torrents/categories`, `torrents/tags`, `transfer/info` |
| Пауза й продовження | `POST`: `torrents/pause`, `torrents/resume` (qBittorrent 4), `torrents/stop`, `torrents/start` (qBittorrent 5) |
| Обмеження швидкості | `GET` чи `POST`: `transfer/downloadLimit`, `transfer/uploadLimit`, `transfer/speedLimitsMode`, `torrents/downloadLimit`, `torrents/uploadLimit`; `POST`: `transfer/setDownloadLimit`, `transfer/setUploadLimit`, `transfer/toggleSpeedLimitsMode`, `torrents/setDownloadLimit`, `torrents/setUploadLimit` (шляхи під `/api/v2/`) |

Усе інше — відмова: екран налаштувань (`/views/preferences.html`), `app/preferences`, `app/setPreferences`, плагіни й запуск
пошуку (`search/*`), додавання й видалення торентів, переміщення, RSS, журнал, вхід і вихід, вимкнення qBittorrent.

- Шлях порівнюється дослівно, тож інший метод чи регістр — відмова. Шлях із `..`, `%`, `;`, `\`, `//`, `.` як сегментом, не ASCII
  чи керувальним символом — відмова ще до порівняння (обхід на кшталт `/css/../api/v2/app/setPreferences` чи `%73earch` не діє).
  Рядок запиту (`?…`) на рішення не впливає.
- Перегляд файлів і трекерів торента (`torrents/files`, `torrents/trackers`) не дозволено: адреси трекерів можуть містити
  особистий ключ. Новий запит додавай у `policy.py` разом із тестом `test_qbittorrent_policy.py`.
- Перелік складено за WebAPI qBittorrent 4.x і 5.x без перевірки на справжньому qBittorrent (тести — з фейком). Якщо якесь вікно
  веб-інтерфейсу не відкривається, у відповіді `403` текст від slate; потрібну дію додай у перелік, а не розширюй його «про запас».

## Як це працює

| Що | Як |
|---|---|
| Порт | slate сам слухає `SLATE_QBIT_PROXY_PORT` (типово `8093`, пише `slate setup qbittorrent`) на тих самих адресах, що й API. Другий сервер у тому ж процесі, як для Prowlarr; запускається лише коли `create_app()` викликано без аргументів. Порт зайнятий → попередження в журналі, slate працює далі |
| qBittorrent | власний порт (`SLATE_QBIT_PORT`, типово 8080; [install.md](install.md#порти)) слухає лише `127.0.0.1` (`WebUI\Address=127.0.0.1` у `qBittorrent.conf`, пише `slate setup qbittorrent`) і в ufw не відкривається ніколи |
| Вхід | slate входить у qBittorrent сам (`SLATE_QBIT_USER` / `SLATE_QBIT_PASSWORD`: `POST /api/v2/auth/login`) і підставляє кукі `SID` у кожен запит. Кукі лежить лише в пам'яті; `403` від qBittorrent → вхід знову й повтор запиту один раз |
| Доступ | `POST /board/qbittorrent/access` → кукі `slate_qbittorrent` (ключ доступу; `HttpOnly`, `SameSite=Strict`) і `{"url": "http://<хост борди>:<порт проксі>/"}`. Без ключа проксі відповідає `403`. Ключ Prowlarr qBittorrent не відкриває: доступи окремі |
| Сигнал, закриття, кілька людей | як для Prowlarr: `PUT` раз на 10 с, доступ до 3 хв без сигналу, `DELETE` одразу після закриття вкладки, у кожного натискання свій ключ |

Проксі (`app/infrastructure/http/qbittorrent_proxy.py`) спільний з Prowlarr за устроєм: перевіряє `Host` і `Origin` (`LanGuard`;
`Host` і `Origin` до qBittorrent йдуть без змін, тож його захист від чужих сторінок (CSRF) працює), не пропускає кукі й
`Authorization` браузера до qBittorrent, а `Set-Cookie` від qBittorrent — до браузера, відхиляє `Upgrade` з `400`, не пише
адрес запитів у журнал. Порядок перевірок: ключ доступу (`403`), WebSocket (`400`), перелік дій (`403`), далі вхід і пересилання.

## Помилки

| Коли | Що бачить людина |
|---|---|
| slate не знає пароля qBittorrent чи порту проксі | у кабінеті картка без кнопки з командою `slate setup qbittorrent`; `POST …/access` → `409` з тим самим текстом |
| qBittorrent не відповідає | `502` «qBittorrent не відповідає. На сервері перевірте службу: systemctl status qbittorrent-nox» — і при натисканні, і пізніше на вкладці; після одужання вкладка працює знову |
| qBittorrent не прийняв пароль | `502` з порадою `slate setup qbittorrent` |

Пароля й сесії qBittorrent нема в адресі, відповідях борди й журналах; адреса вкладки — лише `http://<хост>:<порт>/`.

Перевірка (без мережі): unit `test_qbittorrent_policy.py`, BDD `board_qbittorrent.feature`, `setup_qbittorrent.feature`, Playwright
`web/tests/browser/access.spec.ts`; адаптер `infrastructure/media/qbittorrent_web.py` — E2E `e2e/tests/qbittorrent-board.spec.ts`
(фейковий qBittorrent з входом).
