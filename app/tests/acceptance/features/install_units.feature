# language: uk
Функціонал: Установлення сервісів slate

  Сценарій: Установлення створює системного користувача slate
    Коли виконують установлення сервісів
    Тоді є системний користувач "slate"
    І користувач "slate" входить лише до власної групи
    І користувача "qbittorrent" ніхто не створював

  Сценарій: Установлення пише юніти api, worker, telegram і міграцій
    Коли виконують установлення сервісів
    Тоді є файли "/etc/systemd/system/slate-api.service, /etc/systemd/system/slate-worker.service, /etc/systemd/system/slate-telegram.service, /etc/systemd/system/slate-migrate.service"

  Сценарій: Установлення ставить таймер, що стежить за адресою сервера
    Коли виконують установлення сервісів
    Тоді є файли "/etc/systemd/system/slate-address.service, /etc/systemd/system/slate-address.timer, slate-torrserver-watch.timer"
    І запущено таймер "slate-address.timer, slate-torrserver-watch.timer"

  Сценарій: Канал telegram вмикає процес Telegram
    Коли виконують установлення сервісів для каналу "telegram"
    Тоді увімкнено сервіси "slate-api.service, slate-worker.service, slate-telegram.service, slate-address.timer, slate-torrserver-watch.timer"

  Сценарій: Канал notificator не вмикає процес Telegram
    Коли виконують установлення сервісів для каналу "notificator"
    Тоді увімкнено сервіси "slate-api.service, slate-worker.service, slate-address.timer, slate-torrserver-watch.timer"
    І вимкнено сервіси "slate-telegram.service"

  Сценарій: Без вказаного каналу ставиться канал notificator
    Коли виконують установлення сервісів
    Тоді увімкнено сервіси "slate-api.service, slate-worker.service, slate-address.timer, slate-torrserver-watch.timer"

  Сценарій: Користувач slate, що вже є, не створюється вдруге
    Дано системний користувач "slate" уже є
    Коли виконують установлення сервісів
    Тоді є системний користувач "slate"

  Сценарій: Системі кажуть перечитати юніти до того, як їх вмикають
    Коли виконують установлення сервісів для каналу "telegram"
    Тоді юніти записано, потім перечитано, потім увімкнено

  Сценарій: Зупинка служби воркера сигналить лише сам воркер, а не його ffprobe
    Коли виконують установлення сервісів
    Тоді юніт воркера містить рядок "KillMode=mixed"

  Сценарій: Установлення ставить таймер перевірки завислого TorrServer
    Коли виконують установлення сервісів
    Тоді є файли "/etc/systemd/system/slate-torrserver-watch.service, /etc/systemd/system/slate-torrserver-watch.timer"
    І запущено таймер "slate-torrserver-watch.timer"

  Сценарій: Перевірка TorrServer працює від root, а api й worker прав керувати службами не отримують
    Коли виконують установлення сервісів
    Тоді юніт перевірки TorrServer працює від root
    І юніти api і worker працюють від slate без підвищення прав
    І жодного файлу sudoers чи polkit не записано

  Сценарій: Установлення поверх наявної версії без перевірки додає її
    Дано є наявне встановлення slate без перевірки TorrServer
    Коли виконують установлення сервісів
    Тоді є файли "/etc/systemd/system/slate-torrserver-watch.service, /etc/systemd/system/slate-torrserver-watch.timer"
    І запущено таймер "slate-torrserver-watch.timer"
    І увімкнено сервіси "slate-api.service, slate-worker.service, slate-address.timer, slate-torrserver-watch.timer"

  Сценарій: Повторне установлення з перевіркою TorrServer нічого не змінює
    Коли виконують установлення сервісів двічі
    Тоді після другого запуску все так само, як після першого
