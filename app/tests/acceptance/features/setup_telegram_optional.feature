# language: uk
Функціонал: Майстер slate setup — Telegram за бажанням

  Сценарій: Загальний прохід питає про Telegram, типова відповідь — ні
    Коли запускають загальний прохід
    Тоді майстер питав "telegram:connect"
    І майстер дійшов до кінця
    І токен бота не питали
    І у файлі налаштувань немає "SLATE_CHAT_CHANNEL"
    І у виводі майстра є "slate setup telegram"
    І до Telegram запитів не було

  Сценарій: Відповідь «ні» — Telegram пропущено, решта кроків іде далі
    Дано на питання "telegram:connect" відповідь "ні"
    Коли запускають загальний прохід
    Тоді майстер дійшов до кінця
    І токен бота не питали
    І у файлі налаштувань немає "SLATE_TELEGRAM_BOT_TOKEN"
    І до Telegram запитів не було
    І служби запущено "slate-migrate.service, slate-api.service, slate-worker.service"

  Сценарій: Відповідь «так» — бот і група підключаються
    Дано бот з токеном "111:good"
    І на питання "telegram:connect" відповідь "так"
    І на питання "SLATE_TELEGRAM_BOT_TOKEN" відповідь "111:good"
    І в групі -100500 пише Іван з id 777
    Коли запускають загальний прохід
    Тоді майстер питав "telegram:connect"
    І майстер дійшов до кінця
    І у файлі налаштувань "SLATE_CHAT_CHANNEL" дорівнює "telegram"
    І у файлі налаштувань "SLATE_TELEGRAM_CHAT_ID" дорівнює "-100500"
    І у файлі налаштувань "SLATE_BOOTSTRAP_USERS" дорівнює "777:admin"

  Сценарій: Пізніше slate setup telegram підключає Telegram без питання «Підключити?»
    Дано бот з токеном "111:good"
    І на питання "SLATE_TELEGRAM_BOT_TOKEN" відповідь "111:good"
    І в групі -100500 пише Іван з id 777
    Коли запускають крок "telegram"
    Тоді майстер не питав "telegram:connect"
    І у файлі налаштувань "SLATE_CHAT_CHANNEL" дорівнює "telegram"
    І у файлі налаштувань "SLATE_TELEGRAM_CHAT_ID" дорівнює "-100500"

  Сценарій: Наявне встановлення з Telegram — загальний прохід не питає й не міняє налаштувань
    Дано у файлі налаштувань "SLATE_CHAT_CHANNEL=telegram\nSLATE_TELEGRAM_BOT_TOKEN=111:good\nSLATE_TELEGRAM_CHAT_ID=-100500"
    Коли запускають загальний прохід
    Тоді майстер дійшов до кінця
    І майстер не питав "telegram:connect"
    І у файлі налаштувань "SLATE_CHAT_CHANNEL" дорівнює "telegram"
    І у файлі налаштувань "SLATE_TELEGRAM_BOT_TOKEN" дорівнює "111:good"
    І у файлі налаштувань "SLATE_TELEGRAM_CHAT_ID" дорівнює "-100500"
    І служби запущено "slate-migrate.service, slate-api.service, slate-worker.service, slate-telegram.service"
