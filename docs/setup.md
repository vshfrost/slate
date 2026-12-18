# Майстер `slate setup`

`slate setup` веде по кроках у консолі й пише відповіді в `/etc/slate/slate.env` (права 0600). Запускай від root: теки й ufw
потребують прав.

| Крок | Що робить | Ключі в `slate.env` |
|---|---|---|
| `network` | LAN IP сервера (з `ip -j addr`), порти Jellyfin (8096) і TorrServer (8090) | `SLATE_LAN_IP`, `SLATE_LAN_CIDR`, `SLATE_JELLYFIN_PORT`, `SLATE_TORRSERVER_PORT` |
| `folders` | теки медіа, скачувань і `.strm`; власник `slate`, група qBittorrent, права `2775` | `SLATE_MEDIA_DIR`, `SLATE_DOWNLOADS_DIR`, `SLATE_STRM_DIR`, `SLATE_QBIT_GROUP` |
| `firewall` | `ufw allow from <LAN> to any port <порт> proto tcp` для Jellyfin і TorrServer | — (бере `SLATE_LAN_CIDR` і порти з `network`) |
| `qbittorrent` | логін, пароль і тека збереження; конфіг пишеться до старту; перевірка входом і списком торентів | `SLATE_QBIT_URL`, `SLATE_QBIT_USER`, `SLATE_QBIT_PASSWORD`, `SLATE_QBIT_SAVE_PATH` |
| `torrserver` | адреса й кеш через API TorrServer; перевірка запитом списку торентів | `SLATE_TORRSERVER_URL`, `SLATE_TORRSERVER_CACHE_MB` |
| `tmdb` | ключ TMDB API v3; перевіряється запитом `/authentication`, хибний — повтор, Enter — пропустити (пошук без постерів і другої мови) | `SLATE_TMDB_API_KEY` |
| `telegram` | токен бота (`getMe`), нагадування про privacy mode, пошук групи за першим повідомленням | `SLATE_TELEGRAM_BOT_TOKEN`, `SLATE_TELEGRAM_CHAT_ID`, `SLATE_CHAT_CHANNEL`, `SLATE_BOOTSTRAP_USERS` |
| `prowlarr` | ключ Prowlarr із його `config.xml`, FlareSolverr як проксі, індексатори, які обере людина | `SLATE_PROWLARR_URL`, `SLATE_PROWLARR_API_KEY` |
| `jellyfin` | стартовий майстер Jellyfin через API (адмін, мова), бібліотеки, ключ API для slate | `SLATE_JELLYFIN_URL`, `SLATE_JELLYFIN_API_KEY` |
| `webhook` | плагін Webhook у Jellyfin: ставиться й налаштовується слати «переглянуто» у slate; секрет генерується | `SLATE_JELLYFIN_WEBHOOK_SECRET` |
| `params` | часова зона, ліміт скачувань, профіль ТВ, ремукс | `SLATE_TIMEZONE`, `SLATE_DOWNLOAD_LIMIT_GB`, `SLATE_TV_DOLBY_VISION`, `SLATE_TV_MAX_MBPS`, `SLATE_REMUX_DV_CONVERT` |
| `import` | необов'язково: перенесення даних старого агента ([import.md](import.md)) | — |

```bash
slate setup             # усі кроки по черзі
slate setup folders     # лише один крок; невідомий крок → список доступних, код виходу 2
```

Після кроків (і після `slate update`) запусти `sudo slate doctor`: він перевіряє служби й зв'язки між ними й нічого не змінює ([doctor.md](doctor.md)).

- Крок, чиї ключі вже задані, показує значення й питає «Лишити як є?». Секрети показуються як `(задано)`.
- Адреса з DHCP (скінченний строк оренди в `ip addr`) → попередження закріпити її на роутері чи статично.
- Решта рядків і коментарі `slate.env` лишаються; пишуться тільки ключі кроку. Значення з пробілом чи `#` беруться в лапки.
- `firewall` не вмикає ufw (`ufw enable` — вручну) і не дублює правила: наявне правило пропускається. Спершу пройди `network`.
- Секрети в майстер вводяться без відлуння (`getpass`) і ніколи не виводяться назад.

## Кроки `qbittorrent` і `torrserver`

Спершу `slate install` (сервіси мають стояти), краще й `folders` (типова тека збереження — `SLATE_DOWNLOADS_DIR`), `network` (порт TorrServer).

1. `qbittorrent`: логін (типово `admin`), пароль (вводиш сам, без відлуння, від 6 символів) і тека збереження. Конфіг
   `/var/lib/qbittorrent/qBittorrent/config/qBittorrent.conf` дописується: `WebUI\Port`, `WebUI\Username`, `WebUI\Password_PBKDF2`
   (PBKDF2-SHA512, відкритого пароля в конфігу нема), `Downloads\SavePath`, `Session\DefaultSavePath`. Решта рядків лишається.
   Працюючий qBittorrent спершу зупиняється (він перезаписує конфіг при виході), потім запис і старт. Конфіг не змінився —
   перезапуску нема. Порт веб-інтерфейсу — 8080, той самий, що в юніті (`--webui-port`); `SLATE_QBIT_URL=http://127.0.0.1:8080`.
2. `torrserver`: адреса (типово `http://127.0.0.1:<SLATE_TORRSERVER_PORT>`) і кеш у МБ (типово 256). Налаштування читаються
   `POST /settings {"action":"get"}`, змінюється лише `CacheSize`, усе записується назад `{"action":"set","sets":…}` (TorrServer
   замінює налаштування цілком) і перечитується.
3. Обидва кроки наприкінці роблять запит, як slate: вхід і список торентів у qBittorrent, список торентів у TorrServer. Сервіс не
   відповів (до 10 спроб із паузою 1 с) → повідомлення з порадою `systemctl status …` і питання «Спробувати ще раз?»; відмова →
   помилка, у `slate.env` нічого не пишеться. Неправильний логін чи пароль, відмова запису в TorrServer — так само.
4. Повторний запуск не чіпає торенти (профіль qBittorrent і торенти TorrServer не змінюються) і чужі налаштування TorrServer.
   Той самий пароль лишає наявний хеш.

Ключ питання повтору — `retry:qbittorrent` / `retry:torrserver` (для `--answers`).

## Крок `prowlarr`

Спершу `slate install` і хоч один запуск Prowlarr (`systemctl start prowlarr`): він створює `/var/lib/prowlarr/config.xml`.

1. Ключ береться з `<ApiKey>` у `config.xml` (людина його не вводить) і пишеться в `SLATE_PROWLARR_API_KEY`; адреса — `SLATE_PROWLARR_URL`
   (типово `http://127.0.0.1:9696`). Ключ нікуди не виводиться. Нема `config.xml` → помилка з порадою запустити Prowlarr.
2. FlareSolverr (`http://127.0.0.1:8191`) додається проксі `POST /api/v1/indexerProxy` з тегом `flaresolverr`
   (тег і проксі створюються один раз; наявні не дублюються).
3. Майстер показує публічні індексатори зі схем Prowlarr (`GET /api/v1/indexer/schema`); питання `prowlarr:indexers` — назви
   чи номери через кому, Enter — жодного. Обрані додаються `POST /api/v1/indexer`: схема як є, плюс `enable`, профіль
   застосунків і тег `flaresolverr`. Невідома назва — питання повторюється.
4. Prowlarr сам перевіряє індексатор при додаванні. Не пройшов → рядок «<назва>: не додано — <причина Prowlarr>», решта
   додається далі. Уже доданий індексатор пропускається («вже додано»), тож повтор кроку нічого не дублює.
5. Приватні трекери з логіном не пропонуються: додай їх у Prowlarr вручну.
6. Prowlarr не відповідає або не прийняв ключ → помилка, у `slate.env` нічого не пишеться.

## Крок `telegram`

1. Токен від @BotFather перевіряється `getMe`; хибний — питання повторюється. Токен пишеться у файл одразу.
2. `getMe` каже, чи бот бачить усі повідомлення групи. Якщо ні (privacy mode), майстер нагадує: @BotFather → Bot Settings →
   Group Privacy → Turn off (бота потім вилучити з групи й додати знову) або зробити бота адміном групи.
3. «Напиши в групу»: майстер слухає `getUpdates` (60 с на спробу, до 3 спроб; після кожної тиші друкує, що перевірити).
   Старі повідомлення, особисті чати й повідомлення ботів ігноруються; береться перше повідомлення людини в групі.
4. Пишуться `SLATE_TELEGRAM_CHAT_ID` (id групи), `SLATE_CHAT_CHANNEL=telegram` і автор повідомлення в
   `SLATE_BOOTSTRAP_USERS` як `<id>:admin` (наявні записи лишаються, запис того ж id стає admin). Користувачі потрапляють у
   базу командою `python -m bootstrap.users`.
5. Три спроби без повідомлення → помилка з порадою `slate setup telegram`; у бота задано webhook → `getUpdates` відповідає 409,
   майстер просить зняти webhook (`deleteWebhook`). Канал notificator майстер не налаштовує.

## Крок `jellyfin`

Потребує кроку `folders` (теки) і запущеного Jellyfin; адреса — `http://127.0.0.1:<SLATE_JELLYFIN_PORT>`.

1. Jellyfin ще не налаштований → майстер питає логін і пароль нового адміна (пароль приховано, ніде не зберігається), мову й країну
   метаданих (типово `uk` / `UA`) і проходить стартовий майстер через API; віддалений доступ вимкнено.
2. Jellyfin уже налаштований → майстер питає логін і пароль адміна, хибні — повтор. Стартовий майстер не запускається.
3. Бібліотеки (теки створюються, якщо нема): «Фільми» — `<медіа>/movies`, «Серіали» — `<медіа>/shows`,
   «Фільми (.strm)» — `<.strm>/movies`, «Серіали (.strm)» — `<.strm>/shows`. Бібліотека з такою назвою вже є → пропускається.
4. Ключ API: наявний ключ застосунку `slate` береться як є, нема — створюється. Пишеться в `SLATE_JELLYFIN_API_KEY`, у вивід не потрапляє.
5. Наприкінці — підказка, як додати сервер у клієнті Jellyfin на ТВ.

Імпорту переглядів зі старого Jellyfin нема: історія починається з нуля.

## Крок `webhook`

Після кроку `jellyfin` (потрібні `SLATE_JELLYFIN_URL` і ключ API; нема — помилка з порадою `slate setup jellyfin`). Людина нічого не
налаштовує в Jellyfin руками; адмін-пароль не питається, крок працює ключем API slate.

1. Плагіна `Webhook` нема в `GET /Plugins` → `POST /Packages/Installed/Webhook?assemblyGuid=71552a5a-5c5c-4350-a2ae-ebe451a30173`
   (каталог Jellyfin) і `POST /System/Restart`; майстер чекає, доки Jellyfin знову відповість (до 2 хв). Плагін уже стоїть —
   ні встановлення, ні перезапуску.
2. У налаштуваннях плагіна (`/Plugins/<id>/Configuration`) створюється один вебхук `slate`: подія `PlaybackStop`, лише фільми
   й серії, адреса `http://127.0.0.1:<SLATE_API_PORT, типово 8000>/jellyfin/webhook`, заголовок `Authorization: Bearer <секрет>`,
   шаблон тіла з [played.md](played.md). Чужі вебхуки плагіна не чіпаються.
3. Секрет — `secrets.token_urlsafe(32)`; пишеться в `SLATE_JELLYFIN_WEBHOOK_SECRET` і в заголовок плагіна, у вивід не потрапляє.
   Наявний секрет від 16 символів лишається (його вже знає плагін); коротший замінюється. Після кроку: `systemctl restart slate-api`.
4. Повтор нічого не дублює: вебхук `slate` оновлюється на місці, а коли він уже збігається — Jellyfin нічого не записує.
5. Jellyfin не відповів (3 спроби з паузою 1 с) → повідомлення з порадою `systemctl status jellyfin` і питання «Спробувати ще раз?»
   (`retry:webhook`); відмова → помилка, у `slate.env` нічого не пишеться. Каталог відхилив пакет — помилка без повтору.

## Крок `import`

Останній, необов'язковий: «Перенести дані зі старого агента?» — за замовчуванням «ні», крок пропускається. Потребує, щоб
`slate.env` мав адресу бази (після `slate install`), і щоб у чаті вже писали (див. нижче).

1. Питає теку з файлами старого агента. Нема теки або нема жодного з `watched.md`, `series_watch.json`, `waitlist.json`,
   `speed_log.json` → помилка зі списком файлів, що шукали.
2. У slate ще нема людей чату → помилка з порадою спершу написати в групу з ботом.
3. Показує `старе імʼя → імʼя в чаті (id)`; імена зі старої історії шукаються серед людей чату без урахування регістру. Імені, якого
   нема, крок питає, хто це (імʼя чи id в чаті) — це `--user` імпорту.
4. Лист очікування не порожній → питає, хто його додав (`--waitlist-owner`). Для листа потрібен `SLATE_TMDB_API_KEY`.
5. Запускає той самий імпорт і друкує його звіт: скільки додано, скільки вже було, що пропущено й чому. Повторний запуск
   `slate setup import` нічого не дублює.

Питання для `--answers`: `import:run`, `IMPORT_FOLDER`, `IMPORT_USER:<старе імʼя>`, `IMPORT_WAITLIST_OWNER`.
Імпорту переглядів Jellyfin нема.

## Без розмови (тести)

`slate setup [крок] --answers відповіді.json` бере відповіді з JSON за ключем питання: `{"SLATE_LAN_IP": "192.168.1.20",
"keep:network": false, "firewall:apply": true}`. Ключ питання — ключ налаштування; `keep:<крок>` — «лишити крок», `keep:<КЛЮЧ>` —
«лишити секрет», `firewall:apply` — «додати правила». Для `jellyfin` питання `JELLYFIN_ADMIN_USER`, `JELLYFIN_ADMIN_PASSWORD`, `JELLYFIN_LANGUAGE`, `JELLYFIN_COUNTRY`. Список замість рядка дає відповіді на повторні спроби того самого питання: `{"SLATE_TMDB_API_KEY": ["хибний", "дійсний"]}`.
Питання без відповіді бере типове значення, без типового — помилка з назвою
питання. Те саме питання вдруге (відповідь не пройшла перевірку) — помилка, цикл не крутиться.

## Новий крок

Крок — `Step(name, title, keys, run)` у `application/setup/steps.py`; `run` питає через `ctx.ask` / `ctx.secret`, пише
`ctx.save({...})`. Системні дії (теки, ufw, мережа) — через порт з `application/ports/setup.py` і його адаптер в
`infrastructure/setup/`; сценарій BDD — у `tests/acceptance/features/setup_*.feature`.
