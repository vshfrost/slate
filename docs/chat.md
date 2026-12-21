# Чат

Канал обирає `SLATE_CHAT_CHANNEL`:

| Канал | Обов'язкові змінні | Стан |
|---|---|---|
| `notificator` (типово, також порожнє значення) | `SLATE_CHAT_TOKEN`, `SLATE_NOTIFICATOR_URL`, `SLATE_NOTIFICATOR_TOKEN`, `SLATE_CHAT_CALLBACK_URL` | працює |
| `telegram` (свій бот slate) | `SLATE_TELEGRAM_BOT_TOKEN`, `SLATE_TELEGRAM_CHAT_ID` | працює; вхідні читає окремий процес `python -m bootstrap.telegram` ([нижче](#канал-telegram)) |

Поля іншого каналу не потрібні. Без поля свого каналу slate не стартує й називає поле; невідоме значення каналу — помилка
з переліком допустимих. Токен бота задає лише людина в `infra/.env`; у `repr` налаштувань і в логах його нема.
Канал перевіряється в `bootstrap/settings.py` (`Settings.chat()`), адаптер обирає `build_messenger` у `bootstrap/container.py`.

## Канал telegram

Адаптер `infrastructure/telegram/messenger.py` пише в групу `SLATE_TELEGRAM_CHAT_ID` напряму. Повідомлення й натискання
забирає окремий процес (long polling, `getUpdates`), поруч з app і worker; маршрутів `/chat/*` з цим каналом нема.

```bash
python -m bootstrap.telegram   # з теки app/; у контейнері — тим самим образом
```

Процесу потрібні `SLATE_DATABASE_URL`, `SLATE_CHAT_CHANNEL=telegram`, поля каналу й ті самі налаштування сервісів, що в app;
міграції накочує app. У `infra/compose.yaml` цього процесу ще нема; в E2E він є
(`infra/compose.e2e.telegram.yaml`, [testing.md](testing.md)).

- Беруться лише повідомлення й натискання з групи `SLATE_TELEGRAM_CHAT_ID`; особисті, чужі чати, боти й повідомлення без
  тексту ігноруються. `/команда@бот` — та сама команда. Далі ті самі use case-и й [ролі](#потік), що й від notificator.
- Боту треба бачити всі повідомлення групи: у @BotFather вимкнений Group Privacy або бот — адмін групи.
- Дані натиснутої кнопки беруться з `chat_messages`. Ключ невідомий чи повідомленню понад 30 днів — людина бачить
  «Кнопка застаріла», дія не запускається.
- Позиція в потоці (`telegram_offsets`, по боту) пишеться після кожного оновлення. `SIGTERM` дочекається поточного; якщо
  процес убито посеред обробки, це оновлення виконається вдруге. Позицію, старшу за тиждень, slate не враховує.
- Відповідь не пройшла в Telegram — оновлення не повторюється. Інший збій обробки — до 5 спроб, далі пропуск із записом у лог.
- Telegram недоступний — повтори з паузою 1, 2, 4 … 30 с. HTTP 409 у лозі — бота читає хтось іще (другий процес,
  notificator чи вебхук): лиши одного читача.

| Випадок | Що робить адаптер |
|---|---|
| вигляд | як у notificator: HTML, `<b>заголовок</b>`, рядок `slate · info`, текст; тег — `tg://user?id=…` першим рядком |
| заголовок довший за 300, повідомлення довше за 4096 | обрізає з позначкою `…` |
| картинка | фото з підписом; підпис довший за 1024 — фото і окреме повідомлення з текстом і кнопками |
| Telegram не взяв картинку (400 на `sendPhoto` під час надсилання) | надсилає без неї |
| правка | `None` лишає як було; `message is not modified` — не помилка |
| нова картинка в текстовому повідомленні | іде окремим фото слідом |
| текст у фото з підписом виріс за 1024 | переносить текст окремим повідомленням, підпис прибирає |
| 429 | чекає `retry_after` і повторює, разом 5 спроб |
| інша відмова чи нема мережі | `MessengerUnavailable` |

Кнопки: у `callback_data` (ліміт 64 байти) іде ключ, а дані (`{"action": …, …args}`) лежать у таблиці `chat_messages`
і читаються через `ChatMessageRepository.button_data`. Там же поточний вигляд повідомлення (Bot API не вміє часткових
правок); `SentMessage.id` — ключ запису. Запис живе 30 днів: пізніше правка дає `MessengerUnavailable`. Так само з
повідомленнями, надісланими ще через notificator, після зміни каналу.

## Канал notificator

slate не знає Telegram: людина пише боту, notificator викликає slate, а відповідь іде назад через порт `Messenger`.

## Потік

1. Текст із чату → notificator → `POST /chat/inbound`; натискання кнопки → `POST /chat/action`.
2. Обидва приймають лише сервісний токен notificator (`Authorization: Bearer`): нема чи не Bearer → `401`, чужий → `403`.
   Токен перевіряється раніше за тіло. `/healthz` лишається відкритим.
3. Use case (`application/chat/use_cases.py`) за порядком: хто це (id в каналі → `telegram_users`) → яка дія → чи вистачає ролі → відповідь.
   Нова людина стає користувачем з роллю `user`: бот вітає її на імʼя і виконує запит. Notificator приймає лише чат
   свого бота, тож користувачем стає кожен його учасник. Відмова буває лише за роллю (`reason=role`); хибний id — без відповіді,
   у лог `reason=invalid_id`.
4. Відповідь — `Messenger.send` → `POST /v1/notify` notificator (`plain: true`); HTTP-відповідь slate завжди `204`
   (`502`, якщо notificator не прийняв повідомлення).

`OutgoingMessage.mention` (id користувача) тегає людину: адаптер бере її id і імʼя з `telegram_users` та передає
notificator `mention {id, name}`. Нема прив'язки чи імені — повідомлення йде без тегу. Тег отримують результат пошуку
(автор пошуку), «готово в Jellyfin» (хто скачував) і роздача з листа очікування (хто додав). Правки тег не міняють.

Текст повідомлень, імена людей і токени ніколи не потрапляють у лог і в тіла HTTP-відповідей. Імʼя з чату зберігається
в `telegram_users.name`: для вітання й [перенесення](import.md). Список серіалів — `/series` ([series.md](series.md)).

Роль `user` може все, крім «перестати стежити» (`/series`). Нотатка до переглянутого обмежена не роллю, а тим, хто додав
роздачу ([watched.md](watched.md#хто-пише-нотатку)).

## Нова дія

1. Додай значення в `Action` і роль у `ACTION_ROLES` (`domain/identity/access.py`). Дія без запису в політиці заборонена всім.
2. Команду `/<значення>` додай у `_COMMANDS` (`application/chat/commands.py`); дії-кнопки команд не мають.
3. Додай відповідь у `_ChatUseCase._reply_to` (`application/chat/use_cases.py`).
4. Роль перевіряє use case — не додавай перевірок в HTTP. Сценарій BDD на дію — в `chat_access.feature`.

Кнопка несе дані `{"action": "<значення Action>"}` і `Button.args` (так їх збирає адаптер `Messenger`).
Текст, що не починається з `/`, — пошук ([search.md](search.md)).

## Налаштування slate

| Змінна | Призначення |
|---|---|
| `SLATE_CHAT_CHANNEL` | канал чату: `notificator` (типово) або `telegram` |
| `SLATE_TELEGRAM_BOT_TOKEN` | канал `telegram`: токен бота від @BotFather |
| `SLATE_TELEGRAM_CHAT_ID` | канал `telegram`: id чату |
| `SLATE_CHAT_TOKEN` | сервісний токен, яким notificator викликає slate (його `NOTIFICATOR_CALLBACK_TOKEN_SLATE`), від 16 символів |
| `SLATE_NOTIFICATOR_URL` | адреса notificator, напр. `http://notificator:8781` |
| `SLATE_NOTIFICATOR_TOKEN` | токен slate як клієнта notificator (`NOTIFICATOR_CLIENTS=slate:<токен>`), від 16 символів |
| `SLATE_CHAT_CALLBACK_URL` | адреса `/chat/action`, доступна notificator-у з його мережі |
| `SLATE_CHAT_BOT` | ім'я бота notificator; порожньо — типовий |
| `SLATE_BOOTSTRAP_USERS` | початкові користувачі `id:роль,id:роль`, роль `admin` або `user` |
| `SLATE_VERSION` | версія для `/version`; образ Docker отримує її аргументом `--build-arg SLATE_VERSION=<тег чи sha>`. Без неї береться версія встановленого пакета (та сама, що в `slate --version`: після `slate install`, `slate update` і повернення на іншу версію вона змінюється разом із релізом), а код із репозиторію без релізу показує `dev` |

Токени задає лише людина (`infra/.env`, не в git). Різні токени для двох напрямків.

## Налаштування notificator

```json
{
  "callbacks": {"slate": ["http://<адреса slate>/chat/"]},
  "bots": {"default": {"inbound": {"source": "slate", "url": "http://<адреса slate>/chat/inbound"}}}
}
```

Змінні notificator: `NOTIFICATOR_CLIENTS=slate:<SLATE_NOTIFICATOR_TOKEN>` і `NOTIFICATOR_CALLBACK_TOKEN_SLATE=<SLATE_CHAT_TOKEN>`.
Налаштування самого бота й групи — окрема задача (SL-18).

## Користувачі

Таблиця `users`: id і роль. Прив'язка до Telegram — `telegram_users`: id людини в каналі (`chat_user_id`, унікальний),
`user_id` (одна прив'язка на користувача), імʼя з чату (оновлюється з кожним повідомленням і натисканням). Нову людину
створює перше повідомлення. Початкових (зокрема адмінів) задає `python -m bootstrap.users`
(контейнер запускає його перед API): повторний запуск безпечний — наявному змінює роль, нових створює, решту не чіпає.
Невеликий список у `SLATE_BOOTSTRAP_USERS` — це повний опис початкових користувачів, видалення звідти користувача з бази не прибирає.
