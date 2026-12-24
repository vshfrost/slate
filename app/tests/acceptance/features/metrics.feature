# language: uk
Функціонал: GET /metrics: стан і ресурси апок і сервера для Prometheus

  Передумова:
    Дано на сервері є systemd

  # Адреса й апки

  Сценарій: Метрики віддаються без входу в текстовому форматі Prometheus
    Дано служба "torrserver.service" працює
    Коли запитують "/metrics"
    Тоді відповідь 200
    І відповідь у текстовому форматі Prometheus
    І метрика slate_app_up{app="torrserver"} дорівнює 1

  Сценарій: Чужий Host — 403, свій — метрики
    Коли запитують "/metrics" із Host "evil.example"
    Тоді відповідь 403
    Коли запитують "/metrics" із Host "localhost"
    Тоді відповідь 200

  Сценарій: У відповіді нема назв, імен, шляхів, адрес і ключів
    Дано служба "torrserver.service" працює
    І служба "jellyfin.service" працює
    І у налаштуваннях є адреса, імена й ключі сервера
    Коли запитують "/metrics"
    Тоді відповідь 200
    І у відповіді нема нічого з налаштувань і шляхів тесту
    І мітки у відповіді лише з переліку: app, type, reason, collector, version

  Сценарій: Служба працює — slate_app_up 1
    Дано служба "jellyfin.service" працює
    Коли запитують "/metrics"
    Тоді метрика slate_app_up{app="jellyfin"} дорівнює 1

  Сценарій: Служба увімкнена, але не працює — slate_app_up 0
    Дано служба "jellyfin.service" увімкнена, але не працює
    Коли запитують "/metrics"
    Тоді метрика slate_app_up{app="jellyfin"} дорівнює 0

  Сценарій: Служби нема — жодного рядка про неї
    Дано служба "torrserver.service" працює
    Коли запитують "/metrics"
    Тоді рядків про апку "jellyfin" нема

  Сценарій: Службу вимкнено — жодного рядка про неї
    Дано служба "prowlarr.service" вимкнена
    Коли запитують "/metrics"
    Тоді рядків про апку "prowlarr" нема

  Сценарій: Усі апки slate і сусідні мають свою мітку
    Дано працюють служби "jellyfin.service, torrserver.service, qbittorrent-nox.service, prowlarr.service, flaresolverr.service, postgresql@17-main.service, slate-api.service, slate-worker.service, slate-telegram.service"
    Коли запитують "/metrics"
    Тоді є апки "jellyfin, torrserver, qbittorrent, prowlarr, flaresolverr, postgres, slate-api, slate-worker, slate-telegram"

  Сценарій: Postgres знаходиться за версією в назві служби
    Дано служба "postgresql@18-main.service" працює
    Коли запитують "/metrics"
    Тоді метрика slate_app_up{app="postgres"} дорівнює 1

  Сценарій: Процесорний час служби враховує дочірні процеси
    Дано служба "jellyfin.service" разом із дочірніми процесами спалила 12.5 с процесора
    Коли запитують "/metrics"
    Тоді метрика slate_app_cpu_seconds_total{app="jellyfin"} дорівнює 12.5

  Сценарій: Власна пам'ять окремо від файлового кешу
    Дано служба "jellyfin.service" тримає 300 МБ власної пам'яті і 700 МБ файлового кешу
    Коли запитують "/metrics"
    Тоді метрика slate_app_memory_bytes{app="jellyfin",type="anon"} дорівнює 314572800
    І метрика slate_app_memory_bytes{app="jellyfin",type="file"} дорівнює 734003200

  # Диск і мережа

  Сценарій: Скільки служба прочитала з диска й записала
    Дано служба "jellyfin.service" прочитала з диска 5 МБ і записала 7 МБ
    Коли запитують "/metrics"
    Тоді метрика slate_app_disk_read_bytes_total{app="jellyfin"} дорівнює 5242880
    І метрика slate_app_disk_written_bytes_total{app="jellyfin"} дорівнює 7340032

  Сценарій: Скільки служба отримала мережею й передала
    Дано служба "torrserver.service" отримала мережею 3 МБ і передала 4 МБ
    Коли запитують "/metrics"
    Тоді метрика slate_app_network_receive_bytes_total{app="torrserver"} дорівнює 3145728
    І метрика slate_app_network_transmit_bytes_total{app="torrserver"} дорівнює 4194304

  Сценарій: Диск і мережа є для кожної апки, зокрема Postgres
    Дано працюють служби "jellyfin.service, torrserver.service, qbittorrent-nox.service, prowlarr.service, flaresolverr.service, postgresql@17-main.service, slate-api.service, slate-worker.service, slate-telegram.service"
    Коли запитують "/metrics"
    Тоді диск і мережу видно для апок "jellyfin, torrserver, qbittorrent, prowlarr, flaresolverr, postgres, slate-api, slate-worker, slate-telegram"

  Сценарій: Облік не ввімкнено — рядка нема, а не 0; є лише там, де його ввімкнено
    Дано служба "jellyfin.service" працює без обліку диска й мережі
    І служба "torrserver.service" прочитала з диска 1 МБ і записала 2 МБ
    Коли запитують "/metrics"
    Тоді метрик диска й мережі про апку "jellyfin" нема
    І метрика slate_app_disk_read_bytes_total{app="torrserver"} дорівнює 1048576

  Сценарій: Служба зупинена — диска й мережі про неї нема
    Дано служба "jellyfin.service" увімкнена, але не працює
    І служба "torrserver.service" прочитала з диска 1 МБ і записала 2 МБ
    Коли запитують "/metrics"
    Тоді метрик диска й мережі про апку "jellyfin" нема
    І метрика slate_app_disk_written_bytes_total{app="torrserver"} дорівнює 2097152

  # Перезапуски

  Сценарій: Служба впала й піднялася — зависань це не додає
    Дано служба "torrserver.service" працює
    Коли служба "torrserver.service" упала й піднялася 1 раз
    І запитують "/metrics"
    Тоді метрика slate_app_restarts_total{app="torrserver",reason="crash"} дорівнює 1
    І метрика slate_app_restarts_total{app="torrserver",reason="hang"} дорівнює 0

  Сценарій: Служба впала двічі — лічильник падінь 2
    Дано служба "prowlarr.service" працює
    Коли служба "prowlarr.service" упала й піднялася 2 раз
    І запитують "/metrics"
    Тоді метрика slate_app_restarts_total{app="prowlarr",reason="crash"} дорівнює 2

  Сценарій: Slate перезапустив завислий TorrServer — зависання і його час
    Дано служба "torrserver.service" працює
    І slate перезапустив завислий TorrServer "2026-01-01T09:00:00+00:00"
    Коли запитують "/metrics"
    Тоді метрика slate_app_restarts_total{app="torrserver",reason="hang"} дорівнює 1
    І метрика slate_app_restarts_total{app="torrserver",reason="crash"} дорівнює 0
    І метрика slate_app_last_restart_timestamp_seconds{app="torrserver",reason="hang"} дорівнює часу "2026-01-01T09:00:00+00:00"

  Сценарій: Зависань ще не було — лічильник є і дорівнює нулю
    Дано служба "torrserver.service" працює
    Коли запитують "/metrics"
    Тоді метрика slate_app_restarts_total{app="torrserver",reason="hang"} дорівнює 0
    І метрики slate_app_last_restart_timestamp_seconds про апку "torrserver" нема

  Сценарій: Лічильник зависань переживає перезапуск slate і сервера
    Дано служба "torrserver.service" працює
    І slate перезапустив завислий TorrServer "2026-01-01T09:00:00+00:00"
    І slate перезапустив завислий TorrServer "2026-01-01T10:00:00+00:00"
    Коли slate і сервер перезапущено
    І запитують "/metrics"
    Тоді метрика slate_app_restarts_total{app="torrserver",reason="hang"} дорівнює 2
    І метрика slate_app_last_restart_timestamp_seconds{app="torrserver",reason="hang"} дорівнює часу "2026-01-01T10:00:00+00:00"

  Сценарій: Час останньої завершеної перевірки TorrServer
    Дано служба "torrserver.service" працює
    І перевірка TorrServer завершилася "2026-01-01T09:05:00+00:00"
    Коли запитують "/metrics"
    Тоді метрика slate_watchdog_last_run_timestamp_seconds{app="torrserver"} дорівнює часу "2026-01-01T09:05:00+00:00"

  Сценарій: Нова перевірка пересуває час останнього запуску
    Дано служба "torrserver.service" працює
    І перевірка TorrServer завершилася "2026-01-01T09:05:00+00:00"
    І перевірка TorrServer завершилася "2026-01-01T09:06:00+00:00"
    Коли запитують "/metrics"
    Тоді метрика slate_watchdog_last_run_timestamp_seconds{app="torrserver"} дорівнює часу "2026-01-01T09:06:00+00:00"

  # Сервер і самоперевірка

  Сценарій: Ядра, загальна й доступна пам'ять, версія slate
    Дано на сервері 4 ядра, 16384 МБ пам'яті, з них доступно 6144 МБ
    І версія slate "1.2.3"
    Коли запитують "/metrics"
    Тоді метрика slate_server_cpu_cores дорівнює 4
    І метрика slate_server_memory_total_bytes дорівнює 17179869184
    І метрика slate_server_memory_available_bytes дорівнює 6442450944
    І метрика slate_build_info{version="1.2.3"} дорівнює 1

  Сценарій: Дані systemd зібрано — slate_collector_success 1
    Дано служба "jellyfin.service" працює
    Коли запитують "/metrics"
    Тоді метрика slate_collector_success{collector="systemd"} дорівнює 1

  Сценарій: systemd є, але дані не зібрано — 200, решта метрик на місці
    Дано systemd не віддає дані про служби
    Коли запитують "/metrics"
    Тоді відповідь 200
    І метрика slate_collector_success{collector="systemd"} дорівнює 0
    І рядків про апки нема
    І є метрики сервера і версії

  Сценарій: systemd нема, це контейнер — 200 без апок і без показника збирача
    Дано сервер без systemd
    Коли запитують "/metrics"
    Тоді відповідь 200
    І рядків про апки нема
    І метрики slate_collector_success нема
    І є метрики сервера і версії
