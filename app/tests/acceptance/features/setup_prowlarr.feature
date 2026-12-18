# language: uk
Функціонал: Майстер slate setup — Prowlarr, FlareSolverr і індексатори

  Передумова:
    Дано config.xml Prowlarr із ключем "prowlarr-key-0001"
    І Prowlarr приймає ключ "prowlarr-key-0001"
    І Prowlarr знає індексатори "1337x, YTS, EZTV"

  Сценарій: Ключ береться з config.xml, пишеться у файл і не виводиться
    Дано на питання "prowlarr:indexers" порожня відповідь
    Коли запускають крок "prowlarr"
    Тоді Prowlarr отримував запити лише з ключем "prowlarr-key-0001"
    І у файлі налаштувань "SLATE_PROWLARR_API_KEY" дорівнює "prowlarr-key-0001"
    І у файлі налаштувань "SLATE_PROWLARR_URL" дорівнює "http://127.0.0.1:9696"
    І у виводі майстра немає "prowlarr-key-0001"

  Сценарій: Prowlarr ще не запускався — нема config.xml
    Дано config.xml Prowlarr відсутній
    Коли запускають крок "prowlarr"
    Тоді майстер зупинився з порадою запустити Prowlarr
    І Prowlarr не отримував запитів
    І у файлі налаштувань немає "SLATE_PROWLARR_API_KEY"

  Сценарій: Prowlarr не відповідає
    Дано Prowlarr недоступний
    Коли запускають крок "prowlarr"
    Тоді майстер зупинився з поясненням, що Prowlarr недоступний
    І у файлі налаштувань немає "SLATE_PROWLARR_API_KEY"

  Сценарій: FlareSolverr додається в Prowlarr як проксі з тегом
    Дано на питання "prowlarr:indexers" порожня відповідь
    Коли запускають крок "prowlarr"
    Тоді у Prowlarr один проксі FlareSolverr з адресою "http://127.0.0.1:8191"
    І проксі має тег "flaresolverr"

  Сценарій: Повторний крок не дублює проксі й тег
    Дано на питання "prowlarr:indexers" порожня відповідь
    І на питання "keep:prowlarr" відповідь "ні"
    Коли запускають крок "prowlarr"
    І запускають крок "prowlarr" ще раз
    Тоді у Prowlarr один проксі FlareSolverr з адресою "http://127.0.0.1:8191"
    І у Prowlarr один тег "flaresolverr"

  Сценарій: Людина обирає індексатори зі списку, вони додаються за схемою з тегом проксі
    Дано на питання "prowlarr:indexers" відповідь "1337x, YTS"
    Коли запускають крок "prowlarr"
    Тоді у списку для вибору були "1337x, YTS, EZTV"
    І у Prowlarr додано індексатори "1337x, YTS"
    І індексатори додано з тегом "flaresolverr"

  Сценарій: Приватні трекери не пропонуються
    Дано Prowlarr знає приватний індексатор "SecretTracker"
    І на питання "prowlarr:indexers" порожня відповідь
    Коли запускають крок "prowlarr"
    Тоді у списку для вибору немає "SecretTracker"

  Сценарій: Назву поза списком людина виправляє
    Дано на питання "prowlarr:indexers" відповіді "Nonexistent", "EZTV"
    Коли запускають крок "prowlarr"
    Тоді у виводі майстра є "Nonexistent"
    І у Prowlarr додано індексатори "EZTV"

  Сценарій: Індексатор не пройшов перевірку — причина в повідомленні, інші додаються
    Дано Prowlarr відхиляє індексатор "1337x" з причиною "Unable to connect to indexer"
    І на питання "prowlarr:indexers" відповідь "1337x, YTS, EZTV"
    Коли запускають крок "prowlarr"
    Тоді у виводі майстра є "1337x"
    І у виводі майстра є "Unable to connect to indexer"
    І у Prowlarr додано індексатори "YTS, EZTV"

  Сценарій: Повторний крок не дублює індексатори
    Дано на питання "prowlarr:indexers" відповідь "1337x, YTS"
    І на питання "keep:prowlarr" відповідь "ні"
    Коли запускають крок "prowlarr"
    І запускають крок "prowlarr" ще раз
    Тоді у Prowlarr додано індексатори "1337x, YTS"
    І у Prowlarr кожен індексатор один раз
    І у виводі майстра є "вже додано"
