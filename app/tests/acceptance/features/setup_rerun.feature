# language: uk
Функціонал: Майстер slate setup — повторний запуск, окремі кроки, відповіді з файлу

  Сценарій: Повторний запуск не міняє заданих значень, зокрема паролів
    Дано генератор паролів видає "first-pass", "second-pass"
    Коли запускають майстер на чистому сервері
    І запускають майстер удруге
    Тоді у файлі налаштувань "SLATE_QBIT_PASSWORD" дорівнює "first-pass"
    І у файлі налаштувань "SLATE_STREAM_BASE_URL" дорівнює "http://192.168.1.20:8090"
    І майстер удруге нічого не питав

  Сценарій: Частково налаштований крок лишає наявні логін і пароль
    Дано у файлі налаштувань "SLATE_QBIT_USER=bob\nSLATE_QBIT_PASSWORD=old-secret"
    Коли запускають майстер на чистому сервері
    Тоді у файлі налаштувань "SLATE_QBIT_USER" дорівнює "bob"
    І у файлі налаштувань "SLATE_QBIT_PASSWORD" дорівнює "old-secret"
    І майстер питав лише "SLATE_TV_DOLBY_VISION"

  Структура сценарію: Окремий крок питає все, що питав раніше
    Дано майстер уже пройшов загальний прохід
    І на питання "keep:<крок>" відповідь "ні"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "typed-pass"
    І на питання "firewall:apply" відповідь "ні"
    Коли запускають крок "<крок>" майстра
    Тоді майстер питав "<питання>"

    Приклади:
      | крок        | питання                        |
      | network     | SLATE_LAN_IP                   |
      | network     | SLATE_JELLYFIN_PORT            |
      | network     | SLATE_TORRSERVER_PORT          |
      | folders     | SLATE_MEDIA_DIR                |
      | folders     | SLATE_DOWNLOADS_DIR            |
      | folders     | SLATE_STRM_DIR                 |
      | folders     | SLATE_QBIT_GROUP               |
      | firewall     | firewall:apply                |
      | qbittorrent | SLATE_QBIT_USER                |
      | qbittorrent | keep:SLATE_QBIT_PASSWORD       |
      | qbittorrent | SLATE_QBIT_SAVE_PATH           |
      | torrserver  | SLATE_TORRSERVER_URL           |
      | torrserver  | SLATE_TORRSERVER_CACHE_MB      |
      | params      | SLATE_TIMEZONE                 |
      | params      | SLATE_DOWNLOAD_LIMIT_GB        |
      | params      | SLATE_TV_MAX_MBPS              |
      | params      | SLATE_REMUX_DV_CONVERT         |

  Сценарій: Задана відповідь важливіша за автоматичне значення
    Дано на питання "SLATE_TORRSERVER_PORT" відповідь "9090"
    І на питання "SLATE_MEDIA_DIR" відповідь "/data/media"
    І на питання "SLATE_TIMEZONE" відповідь "Europe/Warsaw"
    І на питання "SLATE_DOWNLOAD_LIMIT_GB" відповідь "10"
    І на питання "SLATE_QBIT_USER" відповідь "bob"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "chosen-pass"
    І TorrServer працює на порту 9090
    Коли запускають майстер на чистому сервері
    Тоді у файлі налаштувань "SLATE_TORRSERVER_PORT" дорівнює "9090"
    І у файлі налаштувань "SLATE_STREAM_BASE_URL" дорівнює "http://192.168.1.20:9090"
    І у файлі налаштувань "SLATE_MEDIA_DIR" дорівнює "/data/media"
    І у файлі налаштувань "SLATE_TIMEZONE" дорівнює "Europe/Warsaw"
    І у файлі налаштувань "SLATE_DOWNLOAD_LIMIT_GB" дорівнює "10"
    І у файлі налаштувань "SLATE_QBIT_USER" дорівнює "bob"
    І у файлі налаштувань "SLATE_QBIT_PASSWORD" дорівнює "chosen-pass"

  Сценарій: Імпорт зі старого агента не питається в загальному проході
    Коли запускають майстер на чистому сервері
    Тоді майстер не питав "import:run"

  Сценарій: Крок import окремо працює й питає про імпорт
    Дано майстер уже пройшов загальний прохід
    І на питання "import:run" відповідь "ні"
    Коли запускають крок "import" майстра
    Тоді майстер питав "import:run"
