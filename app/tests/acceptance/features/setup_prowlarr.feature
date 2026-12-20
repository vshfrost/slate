# language: uk
Функціонал: Майстер slate setup — Prowlarr, FlareSolverr і індексатори

  Передумова:
    Дано config.xml Prowlarr із ключем "prowlarr-key-0001"
    І Prowlarr приймає ключ "prowlarr-key-0001"
    І Prowlarr знає індексатори "NoNaMe Club, Knaben, YTS, Nyaa.si, SubsPlease"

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

  Сценарій: Prowlarr відмовив FlareSolverr з поясненням — причина й порада без Traceback
    Дано Prowlarr відповідає 400 на FlareSolverr: "Unable to connect to FlareSolverr, please check the URL"
    Коли запускають крок "prowlarr"
    Тоді майстер зупинився з причиною "Unable to connect to FlareSolverr, please check the URL" і порадою про FlareSolverr
    І помилка майстра не містить "Traceback"
    І у файлі налаштувань немає "SLATE_PROWLARR_API_KEY"

  Сценарій: Prowlarr відмовив FlareSolverr без зрозумілого тексту — порада й код HTTP
    Дано Prowlarr відповідає 400 на FlareSolverr без тексту
    Коли запускають крок "prowlarr"
    Тоді майстер зупинився з кодом HTTP 400 і порадою про FlareSolverr

  Сценарій: Причина відмови FlareSolverr із ключем Prowlarr не показує ключ
    Дано Prowlarr відповідає 400 на FlareSolverr: "Rejected key prowlarr-key-0001"
    Коли запускають крок "prowlarr"
    Тоді майстер зупинився з порадою про FlareSolverr
    І помилка майстра не містить "prowlarr-key-0001"

  Сценарій: Prowlarr підтверджує FlareSolverr через 45 секунд — крок успішний, решта запитів із лімітом 10 секунд
    Дано на питання "prowlarr:indexers" порожня відповідь
    І Prowlarr перевіряє FlareSolverr 45 секунд
    Коли запускають крок "prowlarr"
    Тоді у Prowlarr один проксі FlareSolverr з адресою "http://127.0.0.1:8191"
    І запити до Prowlarr, крім підключення FlareSolverr, мали ліміт 10 секунд

  Сценарій: Prowlarr не відповів за ліміт перевірки FlareSolverr — зрозуміла помилка
    Дано Prowlarr перевіряє FlareSolverr 90 секунд
    Коли запускають крок "prowlarr"
    Тоді майстер зупинився з поясненням, що Prowlarr недоступний
    І підключення FlareSolverr чекало щонайменше 60 секунд
    І у Prowlarr нема проксі
