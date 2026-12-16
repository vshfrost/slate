# Чат через notificator

slate не знає Telegram: людина пише боту, notificator викликає slate, а відповідь іде назад через порт `Messenger`.

## Потік

1. Текст із чату → notificator → `POST /chat/inbound`; натискання кнопки → `POST /chat/action`.
2. Обидва приймають лише сервісний токен notificator (`Authorization: Bearer`): нема чи не Bearer → `401`, чужий → `403`.
   Токен перевіряється раніше за тіло. `/healthz` лишається відкритим.
3. Use case (`application/chat/use_cases.py`) за порядком: хто це (id в каналі → `users`) → яка дія → чи вистачає ролі → відповідь.
   Невідомій людині завжди «Немає доступу», у лог іде `access denied chat_user_id=… reason=unknown_user`.
4. Відповідь — `Messenger.send` → `POST /v1/notify` notificator (`plain: true`); HTTP-відповідь slate завжди `204`
   (`502`, якщо notificator не прийняв повідомлення).

Текст повідомлень, імена людей і токени ніколи не потрапляють у лог і в тіла HTTP-відповідей. Імʼя з чату зберігається
в `users.name` лише для колонки «хто» в [історії](watched.md). Список серіалів — `/series` ([series.md](series.md)).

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
| `SLATE_CHAT_TOKEN` | сервісний токен, яким notificator викликає slate (його `NOTIFICATOR_CALLBACK_TOKEN_SLATE`), від 16 символів |
| `SLATE_NOTIFICATOR_URL` | адреса notificator, напр. `http://notificator:8781` |
| `SLATE_NOTIFICATOR_TOKEN` | токен slate як клієнта notificator (`NOTIFICATOR_CLIENTS=slate:<токен>`), від 16 символів |
| `SLATE_CHAT_CALLBACK_URL` | адреса `/chat/action`, доступна notificator-у з його мережі |
| `SLATE_CHAT_BOT` | ім'я бота notificator; порожньо — типовий |
| `SLATE_BOOTSTRAP_USERS` | початкові користувачі `id:роль,id:роль`, роль `admin` або `user` |
| `SLATE_VERSION` | версія збірки для `/version`; образ отримує її аргументом `--build-arg SLATE_VERSION=<тег чи sha>` |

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

Таблиця `users`: id, id людини в каналі (`chat_user_id`, унікальний), роль, імʼя з чату. Початкових задає `python -m bootstrap.users`
(контейнер запускає його перед API): повторний запуск безпечний — наявному змінює роль, нових створює, решту не чіпає.
Невеликий список у `SLATE_BOOTSTRAP_USERS` — це повний опис початкових користувачів, видалення звідти користувача з бази не прибирає.
