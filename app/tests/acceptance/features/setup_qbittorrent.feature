# language: uk
Функціонал: Майстер slate setup — qBittorrent

  Сценарій: Конфіг записується до першого старту, пароль вводить людина
    Дано qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    Коли запускають крок "qbittorrent"
    Тоді qBittorrent стартував один раз
    І конфіг на момент першого старту має "WebUI\Port=8080"
    І конфіг на момент першого старту має "WebUI\Username=slate"
    І конфіг на момент першого старту має "Downloads\SavePath=/srv/media/downloads"
    І у файлі налаштувань "SLATE_QBIT_URL" дорівнює "http://127.0.0.1:8080"
    І у файлі налаштувань "SLATE_QBIT_USER" дорівнює "slate"
    І у файлі налаштувань "SLATE_QBIT_PASSWORD" дорівнює "s3cret-pass"
    І у файлі налаштувань "SLATE_QBIT_SAVE_PATH" дорівнює "/srv/media/downloads"

  Сценарій: Типова тека збереження — тека скачувань із кроку folders
    Дано у файлі налаштувань "SLATE_DOWNLOADS_DIR=/srv/media/downloads"
    І qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    Коли запускають крок "qbittorrent"
    Тоді у файлі налаштувань "SLATE_QBIT_SAVE_PATH" дорівнює "/srv/media/downloads"

  Сценарій: Пароль не лежить у конфігу відкритим і не показується
    Дано qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    Коли запускають крок "qbittorrent"
    Тоді конфіг qBittorrent без відкритого пароля "s3cret-pass"
    І у виводі майстра немає "s3cret-pass"

  Сценарій: Запущений qBittorrent зупиняється перед записом конфігу й стартує з новим
    Дано qBittorrent уже запущений зі старим конфігом
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    Коли запускають крок "qbittorrent"
    Тоді qBittorrent спершу зупинено, потім запущено
    І конфіг на момент зупинки мав "WebUI\Username=admin"
    І конфіг на момент першого старту має "WebUI\Username=slate"

  Сценарій: Після кроку slate входить у qBittorrent і бачить торенти
    Дано qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    Коли запускають крок "qbittorrent"
    Тоді qBittorrent отримав вхід і запит списку торентів
    І у виводі майстра є "qBittorrent відповідає"
    І налаштування slate читають qBittorrent за записаними адресою, логіном і паролем

  Сценарій: qBittorrent недоступний — зрозуміле повідомлення й повтор
    Дано qBittorrent ще не запускався
    І qBittorrent не відповідає на перші 2 запити
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    І на питання "retry:qbittorrent" відповідь повтор один раз
    Коли запускають крок "qbittorrent"
    Тоді у виводі майстра є "qBittorrent не відповідає"
    І у виводі майстра є "qBittorrent відповідає"
    І у файлі налаштувань "SLATE_QBIT_URL" дорівнює "http://127.0.0.1:8080"

  Сценарій: Відмова від повтору — майстер зупиняється з поясненням, нічого не записавши в slate.env
    Дано qBittorrent ще не запускався
    І qBittorrent не відповідає на перші 100 запитів
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    І на питання "retry:qbittorrent" відповідь "ні"
    Коли запускають крок "qbittorrent"
    Тоді майстер зупинився з поясненням, що qBittorrent не відповідає
    І у файлі налаштувань немає "SLATE_QBIT_URL"
    І у виводі майстра немає "s3cret-pass"

  Сценарій: Повторний крок не чіпає торенти, чужі налаштування й не перезапускає незмінений qBittorrent
    Дано qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    І крок "qbittorrent" уже пройдено
    І у qBittorrent є торент "Dune.2021.2160p"
    І у конфігу qBittorrent додано рядок "Connection\PortRangeMin=51413"
    І на питання "keep:qbittorrent" відповідь "ні"
    І на питання "keep:SLATE_QBIT_PASSWORD" відповідь "так"
    Коли запускають крок "qbittorrent" ще раз
    Тоді qBittorrent стартував один раз
    І у qBittorrent досі є торент "Dune.2021.2160p"
    І конфіг qBittorrent має рядок "Connection\PortRangeMin=51413"
    І у файлі налаштувань "SLATE_QBIT_PASSWORD" дорівнює "s3cret-pass"

  Сценарій: qBittorrent з борди: власний порт веб-інтерфейсу слухає лише сервер
    Дано qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    Коли запускають крок "qbittorrent"
    Тоді конфіг на момент першого старту має "WebUI\Address=127.0.0.1"
    І ufw не дозволяє порт 8080

  Сценарій: qBittorrent з борди: майстер відкриває порт проксі лише для домашньої мережі
    Дано у файлі налаштувань "SLATE_LAN_CIDR=192.168.1.0/24"
    І qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    Коли запускають крок "qbittorrent"
    Тоді у файлі налаштувань "SLATE_QBIT_PROXY_PORT" дорівнює "8093"
    І ufw дозволяє порт 8093 з "192.168.1.0/24"
    І ufw не дозволяє порт 8080

  Сценарій: qBittorrent з борди: повторний крок не дублює правило й не міняє свій порт проксі
    Дано у файлі налаштувань "SLATE_LAN_CIDR=192.168.1.0/24\nSLATE_QBIT_PROXY_PORT=8130"
    І qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    І крок "qbittorrent" уже пройдено
    І на питання "keep:qbittorrent" відповідь "ні"
    І на питання "keep:SLATE_QBIT_PASSWORD" відповідь "так"
    Коли запускають крок "qbittorrent" ще раз
    Тоді у файлі налаштувань "SLATE_QBIT_PROXY_PORT" дорівнює "8130"
    І ufw має рівно 1 правило для порту 8130

  Сценарій: qBittorrent з борди: без відомої домашньої мережі порт проксі не відкривається
    Дано qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    Коли запускають крок "qbittorrent"
    Тоді у файлі налаштувань немає "SLATE_QBIT_PROXY_PORT"
    І майстер каже, що порт проксі qBittorrent не відкрито: "не знаю домашньої мережі"

  Сценарій: Вибраний при встановленні порт: конфіг, адреса slate й перевірка входу — з ним
    Дано у файлі налаштувань "SLATE_QBIT_PORT=8081"
    І qBittorrent ще не запускався
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    Коли запускають крок "qbittorrent"
    Тоді конфіг на момент першого старту має "WebUI\Port=8081"
    І конфіг на момент першого старту має "WebUI\Address=127.0.0.1"
    І у файлі налаштувань "SLATE_QBIT_URL" дорівнює "http://127.0.0.1:8081"
    І qBittorrent отримав вхід і запит списку торентів
    І налаштування slate читають qBittorrent за записаними адресою, логіном і паролем
    І ufw не дозволяє порт 8081
