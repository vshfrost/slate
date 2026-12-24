# language: uk
Функціонал: Файл налаштувань slate і повторне установлення

  Сценарій: Новий файл налаштувань створюється з правами 0600
    Коли виконують установлення сервісів для каналу "telegram"
    Тоді файл налаштувань має права "0600"
    І у файлі налаштувань є рядок "SLATE_CHAT_CHANNEL=telegram"

  Сценарій: Наявний файл налаштувань не перезаписується
    Дано є файл налаштувань з вмістом "SLATE_DATABASE_URL=postgresql+psycopg://slate@db/slate"
    Коли виконують установлення сервісів для каналу "telegram"
    Тоді файл налаштувань лишився з вмістом "SLATE_DATABASE_URL=postgresql+psycopg://slate@db/slate" і правами "0640"

  Сценарій: Повторний запуск нічого не дублює
    Коли виконують установлення сервісів двічі
    Тоді після другого запуску все так само, як після першого

  Сценарій: Канал, не вказаний при повторному запуску, береться з наявного файлу налаштувань
    Дано є файл налаштувань з вмістом "SLATE_CHAT_CHANNEL=telegram"
    Коли виконують установлення сервісів
    Тоді увімкнено сервіси "slate-api.service, slate-worker.service, slate-telegram.service, slate-address.timer, slate-torrserver-watch.timer"

  Сценарій: Файл налаштувань без каналу — лише борда
    Дано є файл налаштувань з вмістом "SLATE_DATABASE_URL=postgresql+psycopg://slate@db/slate"
    Коли виконують установлення сервісів
    Тоді увімкнено сервіси "slate-api.service, slate-worker.service, slate-address.timer, slate-torrserver-watch.timer"

  Сценарій: Канал, вказаний явно, вирішує, що вмикати, а файл налаштувань не чіпає
    Дано є файл налаштувань з вмістом "SLATE_CHAT_CHANNEL="
    Коли виконують установлення сервісів для каналу "telegram"
    Тоді увімкнено сервіси "slate-api.service, slate-worker.service, slate-telegram.service, slate-address.timer, slate-torrserver-watch.timer"
    І файл налаштувань лишився з вмістом "SLATE_CHAT_CHANNEL=" і правами "0640"

  Сценарій: Шаблон налаштувань каналу telegram просить токен бота й чат
    Коли виконують установлення сервісів для каналу "telegram"
    Тоді у файлі налаштувань є рядок "# SLATE_TELEGRAM_BOT_TOKEN="
    І у файлі налаштувань є рядок "# SLATE_TELEGRAM_CHAT_ID="
    І у файлі налаштувань немає рядка "# SLATE_CHAT_TOKEN="

  Сценарій: Без каналу новий файл налаштувань нічого не вибирає й не просить полів каналу
    Коли виконують установлення сервісів
    Тоді у файлі налаштувань є рядок "# SLATE_CHAT_CHANNEL="
    І у файлі налаштувань немає рядка "SLATE_CHAT_CHANNEL=telegram"
    І у файлі налаштувань немає рядка "# SLATE_TELEGRAM_BOT_TOKEN="
    І увімкнено сервіси "slate-api.service, slate-worker.service, slate-address.timer, slate-torrserver-watch.timer"
    І вимкнено сервіси "slate-telegram.service"

  Структура сценарію: <команда> на старому slate.env з каналом notificator відмовляє з порадою
    Дано сервер Debian 13 з файлом налаштувань "SLATE_CHAT_CHANNEL=notificator"
    Коли виконують команду "<команда>"
    Тоді команда відмовила: канал notificator прибрано, виконай "slate setup telegram"
    І на сервері нічого не змінено

    Приклади:
      | команда                                       |
      | slate install                                 |
      | slate install --slate-only                    |
      | slate install --slate-only --channel telegram |

  Сценарій: slate install --channel notificator відхиляється з порадою
    Дано сервер Debian 13 без файлу налаштувань
    Коли виконують команду "slate install --slate-only --channel notificator"
    Тоді команда відмовила: канал notificator прибрано, виконай "slate setup telegram"
    І на сервері нічого не змінено

  Сценарій: Повторне установлення з перевіркою TorrServer нічого не змінює
    Коли виконують установлення сервісів двічі
    Тоді є файли "/etc/systemd/system/slate-torrserver-watch.service, /etc/systemd/system/slate-torrserver-watch.timer"
    І після другого запуску все так само, як після першого
