# language: uk
Функціонал: slate install ставить сервіси по одному

  Передумова:
    Дано сервер Debian 13

  Сценарій: Кроки йдуть по черзі, і кожен показує прогрес
    Коли виконують slate install
    Тоді прогрес містить по порядку "[1/11] Користувач і сервіси slate: встановлюю, [2/11] PostgreSQL: встановлюю, [3/11] FFmpeg: встановлюю, [4/11] MKVToolNix: встановлюю, [5/11] qbittorrent-nox: встановлюю, [6/11] ufw: встановлюю, [7/11] TorrServer: встановлюю, [8/11] Prowlarr: встановлюю, [9/11] FlareSolverr: встановлюю, [10/11] dovi_tool: встановлюю, [11/11] Jellyfin: встановлюю"
    І прогрес містить "[11/11] Jellyfin: готово"

  Сценарій: Пакети Debian ставляться
    Коли виконують slate install
    Тоді встановлено пакети "postgresql, ffmpeg, mkvtoolnix, qbittorrent-nox, ufw, jellyfin"

  Сценарій: Для Chrome із FlareSolverr ставляться xvfb і системні бібліотеки
    Коли виконують slate install
    Тоді встановлено пакети "xvfb, libdrm2, libwayland-server0, libxcb1, libnss3, fontconfig-config"

  Сценарій: Пакети FlareSolverr ставляться до запуску його сервісу
    Коли виконують slate install
    Тоді пакети "xvfb, libdrm2, libwayland-server0, libxcb1, libnss3, fontconfig-config" поставлено до запуску "flaresolverr.service"

  Сценарій: FlareSolverr уже стоїть без libnss3 — повторний запуск доставляє пакет і перезапускає сервіс
    Дано FlareSolverr поставлено раніше без пакета "libnss3"
    Коли виконують slate install
    Тоді прогрес містить "[9/11] FlareSolverr: встановлюю"
    І встановлено пакети "libnss3"
    І пакети "libnss3" поставлено до перезапуску "flaresolverr.service"
    І сервіс "flaresolverr.service" перезапущено один раз

  Сценарій: FlareSolverr і всі його пакети на місці — крок пропускається без перезапуску
    Коли виконують slate install двічі
    Тоді прогрес другого запуску містить "[9/11] FlareSolverr: уже встановлено, пропускаю"
    І пакет "libnss3" ставився один раз
    І сервіс "flaresolverr.service" не перезапускався

  Сценарій: Уже встановлене пропускається
    Дано встановлено пакети "ffmpeg, mkvtoolnix"
    Коли виконують slate install
    Тоді прогрес містить "[3/11] FFmpeg: уже встановлено, пропускаю"
    І прогрес містить "[4/11] MKVToolNix: уже встановлено, пропускаю"
    І пакет "ffmpeg" не ставився
    І пакет "mkvtoolnix" не ставився
    І встановлено пакети "ufw, jellyfin"

  Сценарій: Повторний запуск після успіху нічого не ставить удруге
    Коли виконують slate install двічі
    Тоді кожен пакет і кожне завантаження ставилися один раз
    І прогрес другого запуску містить "[11/11] Jellyfin: уже встановлено, пропускаю"
    І прогрес другого запуску містить "[7/11] TorrServer: уже встановлено, пропускаю"
    І прогрес другого запуску містить "[9/11] FlareSolverr: уже встановлено, пропускаю"
    І пакет "xvfb" ставився один раз

  Сценарій: TorrServer, Prowlarr, FlareSolverr і qbittorrent-nox отримують юніти
    Коли виконують slate install
    Тоді є файли "/etc/systemd/system/torrserver.service, /etc/systemd/system/prowlarr.service, /etc/systemd/system/flaresolverr.service, /etc/systemd/system/qbittorrent-nox.service"

  Сценарій: Ці чотири сервіси вмикаються й стартують
    Коли виконують slate install
    Тоді увімкнено й запущено сервіси "torrserver.service, prowlarr.service, flaresolverr.service, qbittorrent-nox.service"

  Сценарій: Сервіс стартує після того, як юніт записано й перечитано
    Коли виконують slate install
    Тоді юніт "torrserver.service" записано, потім перечитано, потім увімкнено й запущено

  Сценарій: Кожен сервіс має свого системного користувача з домашньою текою
    Коли виконують slate install
    Тоді є користувачі з теками "torrserver:/var/lib/torrserver, prowlarr:/var/lib/prowlarr, flaresolverr:/var/lib/flaresolverr, qbittorrent:/var/lib/qbittorrent"

  Сценарій: Бінарники лягають у свої теки
    Коли виконують slate install
    Тоді розпаковано в "/opt/slate/services/torrserver/TorrServer, /opt/slate/services/prowlarr, /opt/slate/services/flaresolverr, /usr/local/bin"

  Сценарій: Версію записано останньою, тож перерваний крок не вважається готовим
    Коли виконують slate install
    Тоді файл версії "/opt/slate/services/torrserver/VERSION" має вміст "1.0-test" і записаний після запуску сервісу

  Сценарій: Jellyfin ставиться з офіційного репозиторію з перевіреним ключем
    Коли виконують slate install
    Тоді є файли "/etc/apt/keyrings/jellyfin.asc, /etc/apt/sources.list.d/jellyfin.sources"
    І джерело Jellyfin містить рядок "Suites: trixie"
    І джерело Jellyfin записано й оновлено до встановлення пакета "jellyfin"

  Сценарій: На іншій системі установлення зупиняється, нічого не змінивши
    Дано сервер Ubuntu 24.04
    Коли виконують slate install
    Тоді встановлення зупинено з повідомленням, що містить "Debian 13"
    І на сервері нічого не змінено

  Сценарій: slate входить до групи qbittorrent
    Коли виконують slate install
    Тоді користувач "slate" входить до груп "slate, qbittorrent"

  Сценарій: Інші групи slate не змінюються
    Дано користувач "slate" уже входить до груп "slate, video"
    Коли виконують slate install
    Тоді користувач "slate" входить до груп "slate, video, qbittorrent"

  Сценарій: slate додається до групи до запуску qBittorrent
    Коли виконують slate install
    Тоді користувача "slate" додано до групи "qbittorrent" до запуску "qbittorrent-nox.service"

  Сценарій: Юніт qBittorrent створює файли з правами на запис для групи
    Коли виконують slate install
    Тоді юніт "/etc/systemd/system/qbittorrent-nox.service" містить рядок "UMask=0002"

  Сценарій: Повторний запуск не додає slate до групи удруге
    Коли виконують slate install двічі
    Тоді користувача "slate" додавали до групи "qbittorrent" один раз
    І користувач "slate" входить до груп "slate, qbittorrent"
    І прогрес другого запуску містить "[5/11] qbittorrent-nox: уже встановлено, пропускаю"

  Сценарій: Раніше поставлений qBittorrent без UMask і групи доробляється
    Дано qbittorrent поставлено раніше: пакет, користувач і юніт без UMask
    Коли виконують slate install
    Тоді прогрес містить "[5/11] qbittorrent-nox: встановлюю"
    І користувач "slate" входить до груп "slate, qbittorrent"
    І юніт "/etc/systemd/system/qbittorrent-nox.service" містить рядок "UMask=0002"
