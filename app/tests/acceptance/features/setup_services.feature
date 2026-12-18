# language: uk
Функціонал: Майстер slate setup — після кроків slate бачить qBittorrent і TorrServer

  Сценарій: Обидва кроки підряд, slate читає обидва сервіси
    Дано qBittorrent і TorrServer ще не налаштовані
    І на питання "SLATE_QBIT_USER" відповідь "slate"
    І на питання "SLATE_QBIT_PASSWORD" відповідь "s3cret-pass"
    І на питання "SLATE_QBIT_SAVE_PATH" відповідь "/srv/media/downloads"
    І на питання "SLATE_TORRSERVER_CACHE_MB" відповідь "256"
    Коли запускають майстер із кроками qBittorrent і TorrServer
    Тоді slate бачить qBittorrent і TorrServer за адресами з налаштувань
