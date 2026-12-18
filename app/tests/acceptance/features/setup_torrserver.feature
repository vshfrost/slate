# language: uk
Функціонал: Майстер slate setup — TorrServer

  Сценарій: Налаштування йдуть через API TorrServer, решта лишається
    Дано TorrServer працює зі стандартними налаштуваннями
    І на питання "SLATE_TORRSERVER_CACHE_MB" відповідь "256"
    Коли запускають крок "torrserver"
    Тоді TorrServer отримав розмір кешу 268435456 байт
    І TorrServer зберіг "ReaderReadAHead" зі значенням 95
    І у файлі налаштувань "SLATE_TORRSERVER_URL" дорівнює "http://127.0.0.1:8090"
    І у файлі налаштувань "SLATE_TORRSERVER_CACHE_MB" дорівнює "256"

  Сценарій: Типова адреса — порт TorrServer із кроку network
    Дано у файлі налаштувань "SLATE_TORRSERVER_PORT=8091"
    І TorrServer працює на порту 8091
    І на питання "SLATE_TORRSERVER_CACHE_MB" відповідь "256"
    Коли запускають крок "torrserver"
    Тоді у файлі налаштувань "SLATE_TORRSERVER_URL" дорівнює "http://127.0.0.1:8091"

  Сценарій: Після кроку slate бачить TorrServer і його торенти
    Дано TorrServer працює зі стандартними налаштуваннями
    І у TorrServer є торент "Dune.2021.2160p"
    І на питання "SLATE_TORRSERVER_CACHE_MB" відповідь "256"
    Коли запускають крок "torrserver"
    Тоді TorrServer отримав запит списку торентів
    І у виводі майстра є "TorrServer відповідає"
    І налаштування slate читають TorrServer за записаною адресою і бачать торент "Dune.2021.2160p"

  Сценарій: Хибний розмір кешу — повтор питання
    Дано TorrServer працює зі стандартними налаштуваннями
    І на питання "SLATE_TORRSERVER_CACHE_MB" відповіді "багато", "256"
    Коли запускають крок "torrserver"
    Тоді у виводі майстра є "Розмір кешу"
    І TorrServer отримав розмір кешу 268435456 байт

  Сценарій: TorrServer недоступний — зрозуміле повідомлення й повтор
    Дано TorrServer працює зі стандартними налаштуваннями
    І TorrServer не відповідає на перші 2 запити
    І на питання "SLATE_TORRSERVER_CACHE_MB" відповідь "256"
    І на питання "retry:torrserver" відповідь повтор один раз
    Коли запускають крок "torrserver"
    Тоді у виводі майстра є "TorrServer не відповідає"
    І у виводі майстра є "TorrServer відповідає"
    І TorrServer отримав розмір кешу 268435456 байт

  Сценарій: Відмова від повтору — майстер зупиняється з поясненням, нічого не записавши в slate.env
    Дано TorrServer працює зі стандартними налаштуваннями
    І TorrServer не відповідає на перші 100 запитів
    І на питання "SLATE_TORRSERVER_CACHE_MB" відповідь "256"
    І на питання "retry:torrserver" відповідь "ні"
    Коли запускають крок "torrserver"
    Тоді майстер зупинився з поясненням, що TorrServer не відповідає
    І у файлі налаштувань немає "SLATE_TORRSERVER_URL"

  Сценарій: TorrServer відхилив налаштування — пояснення без повтору
    Дано TorrServer працює зі стандартними налаштуваннями
    І TorrServer відхиляє запис налаштувань
    І на питання "SLATE_TORRSERVER_CACHE_MB" відповідь "256"
    І на питання "retry:torrserver" відповідь "ні"
    Коли запускають крок "torrserver"
    Тоді майстер зупинився з поясненням, що TorrServer відхилив налаштування
    І у файлі налаштувань немає "SLATE_TORRSERVER_URL"

  Сценарій: Повторний крок не чіпає торенти й чужі налаштування
    Дано TorrServer працює зі стандартними налаштуваннями
    І на питання "SLATE_TORRSERVER_CACHE_MB" відповідь "256"
    І крок "torrserver" уже пройдено
    І у TorrServer є торент "Dune.2021.2160p"
    І у TorrServer людина ввімкнула "UseDisk" і задала "TorrentsSavePath" "/data/ts"
    І на питання "keep:torrserver" відповідь "ні"
    Коли запускають крок "torrserver" ще раз
    Тоді TorrServer отримав розмір кешу 268435456 байт
    І TorrServer зберіг "UseDisk" зі значенням true
    І TorrServer зберіг "TorrentsSavePath" зі значенням "/data/ts"
    І у TorrServer досі є торент "Dune.2021.2160p"
