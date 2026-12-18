# Майстер `slate setup`

`slate setup` веде по кроках у консолі й пише відповіді в `/etc/slate/slate.env` (права 0600). Запускай від root: теки й ufw
потребують прав.

| Крок | Що робить | Ключі в `slate.env` |
|---|---|---|
| `network` | LAN IP сервера (з `ip -j addr`), порти Jellyfin (8096) і TorrServer (8090) | `SLATE_LAN_IP`, `SLATE_LAN_CIDR`, `SLATE_JELLYFIN_PORT`, `SLATE_TORRSERVER_PORT` |
| `folders` | теки медіа, скачувань і `.strm`; власник `slate`, група qBittorrent, права `2775` | `SLATE_MEDIA_DIR`, `SLATE_DOWNLOADS_DIR`, `SLATE_STRM_DIR`, `SLATE_QBIT_GROUP` |
| `firewall` | `ufw allow from <LAN> to any port <порт> proto tcp` для Jellyfin і TorrServer | — (бере `SLATE_LAN_CIDR` і порти з `network`) |
| `tmdb` | ключ TMDB API v3; перевіряється запитом `/authentication`, хибний — повтор, Enter — пропустити (пошук без постерів і другої мови) | `SLATE_TMDB_API_KEY` |
| `telegram` | токен бота (`getMe`), нагадування про privacy mode, пошук групи за першим повідомленням | `SLATE_TELEGRAM_BOT_TOKEN`, `SLATE_TELEGRAM_CHAT_ID`, `SLATE_CHAT_CHANNEL`, `SLATE_BOOTSTRAP_USERS` |
| `params` | часова зона, ліміт скачувань, профіль ТВ, ремукс | `SLATE_TIMEZONE`, `SLATE_DOWNLOAD_LIMIT_GB`, `SLATE_TV_DOLBY_VISION`, `SLATE_TV_MAX_MBPS`, `SLATE_REMUX_DV_CONVERT` |
| `import` | необов'язково: перенесення даних старого агента ([import.md](import.md)) | — |

```bash
slate setup             # усі кроки по черзі
slate setup folders     # лише один крок; невідомий крок → список доступних, код виходу 2
```

- Крок, чиї ключі вже задані, показує значення й питає «Лишити як є?». Секрети показуються як `(задано)`.
- Адреса з DHCP (скінченний строк оренди в `ip addr`) → попередження закріпити її на роутері чи статично.
- Решта рядків і коментарі `slate.env` лишаються; пишуться тільки ключі кроку. Значення з пробілом чи `#` беруться в лапки.
- `firewall` не вмикає ufw (`ufw enable` — вручну) і не дублює правила: наявне правило пропускається. Спершу пройди `network`.
- Секрети в майстер вводяться без відлуння (`getpass`) і ніколи не виводяться назад.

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
«лишити секрет», `firewall:apply` — «додати правила». Список замість рядка дає відповіді на повторні спроби того самого питання: `{"SLATE_TMDB_API_KEY": ["хибний", "дійсний"]}`.
Питання без відповіді бере типове значення, без типового — помилка з назвою
питання. Те саме питання вдруге (відповідь не пройшла перевірку) — помилка, цикл не крутиться.

## Новий крок

Крок — `Step(name, title, keys, run)` у `application/setup/steps.py`; `run` питає через `ctx.ask` / `ctx.secret`, пише
`ctx.save({...})`. Системні дії (теки, ufw, мережа) — через порт з `application/ports/setup.py` і його адаптер в
`infrastructure/setup/`; сценарій BDD — у `tests/acceptance/features/setup_*.feature`.
