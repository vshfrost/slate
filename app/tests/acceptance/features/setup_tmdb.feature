# language: uk
Функціонал: Майстер slate setup — ключ TMDB

  Сценарій: Дійсний ключ перевіряється запитом до TMDB і пишеться у файл
    Дано TMDB приймає ключ "tmdb-good-key"
    І на питання "SLATE_TMDB_API_KEY" відповідь "tmdb-good-key"
    Коли запускають крок "tmdb"
    Тоді TMDB отримав запити з ключами "tmdb-good-key"
    І у файлі налаштувань "SLATE_TMDB_API_KEY" дорівнює "tmdb-good-key"

  Сценарій: Хибний ключ — повтор питання
    Дано TMDB приймає ключ "tmdb-good-key"
    І на питання "SLATE_TMDB_API_KEY" відповіді "tmdb-wrong", "tmdb-good-key"
    Коли запускають крок "tmdb"
    Тоді TMDB отримав запити з ключами "tmdb-wrong, tmdb-good-key"
    І у виводі майстра є "Ключ не підійшов"
    І у файлі налаштувань "SLATE_TMDB_API_KEY" дорівнює "tmdb-good-key"

  Сценарій: Порожня відповідь пропускає ключ — без постерів
    Дано TMDB приймає ключ "tmdb-good-key"
    І на питання "SLATE_TMDB_API_KEY" порожня відповідь
    Коли запускають крок "tmdb"
    Тоді TMDB не отримував запитів
    І у файлі налаштувань "SLATE_TMDB_API_KEY" дорівнює ""
    І у виводі майстра є "без постерів"

  Сценарій: TMDB недоступний — майстер зупиняється і не вважає ключ хибним
    Дано TMDB приймає ключ "tmdb-good-key"
    І TMDB недоступний
    І на питання "SLATE_TMDB_API_KEY" відповідь "tmdb-good-key"
    Коли запускають крок "tmdb"
    Тоді майстер зупинився з поясненням, що TMDB недоступний
    І у файлі налаштувань немає "SLATE_TMDB_API_KEY"

  Сценарій: Ключ не показується у виводі
    Дано TMDB приймає ключ "tmdb-good-key"
    І на питання "SLATE_TMDB_API_KEY" відповідь "tmdb-good-key"
    Коли запускають крок "tmdb"
    Тоді у файлі налаштувань "SLATE_TMDB_API_KEY" дорівнює "tmdb-good-key"
    І у виводі майстра немає "tmdb-good-key"
