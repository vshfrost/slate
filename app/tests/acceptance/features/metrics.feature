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
    І мітки у відповіді лише з переліку: app, type, reason, collector, version, state, kind, result, storage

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

  Сценарій: systemd віддає [no data] — рядків мережі нема, а не 0; решта метрик апки на місці
    Дано служба "postgresql@17-main.service" прочитала з диска 1 МБ, а мережу systemd віддає як [no data]
    Коли запитують "/metrics"
    Тоді метрики slate_app_network_receive_bytes_total про апку "postgres" нема
    І метрики slate_app_network_transmit_bytes_total про апку "postgres" нема
    І метрика slate_app_disk_read_bytes_total{app="postgres"} дорівнює 1048576
    І метрика slate_app_up{app="postgres"} дорівнює 1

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
    І метрики slate_collector_success для збирача systemd нема
    І є метрики сервера і версії

  # Задачі

  Сценарій: Задачі в черзі й у роботі
    Дано у черзі 3 задачі "ping", час яких настав
    І у роботі 2 задачі "mail"
    Коли запитують "/metrics"
    Тоді метрика slate_jobs{state="queued"} дорівнює 3
    І метрика slate_jobs{state="running"} дорівнює 2

  Сценарій: Задач нема — обидва стани 0
    Коли запитують "/metrics"
    Тоді метрика slate_jobs{state="queued"} дорівнює 0
    І метрика slate_jobs{state="running"} дорівнює 0

  Сценарій: Завершена задача — плюс один за видом і результатом
    Дано задача "ping" завершилась успішно
    І задача "ping" завершилась успішно
    І задача "ping" провалилась остаточно
    І задача "mail" провалилась остаточно
    Коли запитують "/metrics"
    Тоді метрика slate_jobs_finished_total{kind="ping",result="succeeded"} дорівнює 2
    І метрика slate_jobs_finished_total{kind="ping",result="failed"} дорівнює 1
    І метрика slate_jobs_finished_total{kind="mail",result="failed"} дорівнює 1

  Сценарій: Невдала спроба, після якої буде повтор, у failed не рахується
    Дано задача "ping" провалилась і чекає повтору
    Коли запитують "/metrics"
    Тоді метрика slate_jobs{state="queued"} дорівнює 1
    І метрики slate_jobs_finished_total нема або вона дорівнює 0

  Сценарій: Вік найстарішої задачі, час якої вже настав
    Дано у черзі задача "ping", час якої настав 120 с тому
    І у черзі задача "mail", час якої настав 30 с тому
    І у черзі задача "ping", час якої настане за 60 хв
    Коли запитують "/metrics"
    Тоді метрика slate_jobs_oldest_due_age_seconds дорівнює 120

  Сценарій: Нема задач, час яких настав, — вік 0
    Дано у черзі задача "ping", час якої настане за 60 хв
    І у роботі 1 задачі "mail"
    Коли запитують "/metrics"
    Тоді метрика slate_jobs_oldest_due_age_seconds дорівнює 0

  # Зв'язки

  Сценарій: Апка відповідає — 1, не відповідає — 0
    Дано налаштовано апки "jellyfin, prowlarr"
    І апка "prowlarr" не відповідає
    Коли запитують "/metrics"
    Тоді метрика slate_dependency_up{app="jellyfin"} дорівнює 1
    І метрика slate_dependency_up{app="prowlarr"} дорівнює 0

  Сценарій: Апку не налаштовано — рядка нема
    Дано налаштовано апки "jellyfin"
    Коли запитують "/metrics"
    Тоді метрика slate_dependency_up{app="jellyfin"} дорівнює 1
    І метрика slate_dependency_up{app="torrserver"} дорівнює 1
    І метрики slate_dependency_up про апку "prowlarr" нема
    І метрики slate_dependency_up про апку "qbittorrent" нема

  Сценарій: Активні роздачі TorrServer
    Дано у TorrServer 3 активних роздач
    Коли запитують "/metrics"
    Тоді метрика slate_torrents_active{app="torrserver"} дорівнює 3

  Сценарій: TorrServer не віддає список — рядка про роздачі нема
    Дано TorrServer не віддає список роздач
    Коли запитують "/metrics"
    Тоді метрики slate_torrents_active про апку "torrserver" нема
    І метрика slate_dependency_up{app="torrserver"} дорівнює 1

  # Скачування й місце

  Сценарій: Активні скачування, зайняте ними місце й ліміт
    Дано налаштовано апки "qbittorrent"
    І ліміт скачувань 100 ГБ
    І у qBittorrent скачується торент категорії "slate" на 10 ГБ
    І у qBittorrent скачується торент категорії "slate" на 20 ГБ
    І у qBittorrent скачаний торент категорії "slate" на 5 ГБ
    І у qBittorrent скачується торент категорії "інша" на 50 ГБ
    Коли запитують "/metrics"
    Тоді метрика slate_downloads_active дорівнює 2
    І метрика slate_downloads_used_bytes дорівнює 37580963840
    І метрика slate_downloads_limit_bytes дорівнює 107374182400

  Сценарій: Скачувань нема — 0 і ліміт із налаштувань
    Дано налаштовано апки "qbittorrent"
    Коли запитують "/metrics"
    Тоді метрика slate_downloads_active дорівнює 0
    І метрика slate_downloads_used_bytes дорівнює 0
    І метрика slate_downloads_limit_bytes дорівнює 75161927680

  Сценарій: qBittorrent не відповідає — метрик скачувань нема, апка 0
    Дано налаштовано апки "qbittorrent"
    І апка "qbittorrent" не відповідає
    Коли запитують "/metrics"
    Тоді метрик slate_downloads_active немає
    І метрик slate_downloads_used_bytes немає
    І метрика slate_dependency_up{app="qbittorrent"} дорівнює 0

  Сценарій: qBittorrent не налаштовано — метрик скачувань нема
    Коли запитують "/metrics"
    Тоді метрик slate_downloads_active немає
    І метрик slate_downloads_used_bytes немає
    І метрика slate_downloads_limit_bytes дорівнює 75161927680

  Сценарій: Місце теки скачувань
    Дано тека скачувань 500 ГБ, вільно 120 ГБ
    Коли запитують "/metrics"
    Тоді метрика slate_storage_size_bytes{storage="downloads"} дорівнює 536870912000
    І метрика slate_storage_free_bytes{storage="downloads"} дорівнює 128849018880

  Сценарій: Справжня тека скачувань міряється на диску
    Дано тека скачувань є на диску
    Коли запитують "/metrics"
    Тоді тека скачувань видно за місцем і вільним місцем

  Сценарій: Теку скачувань не задано — рядків про місце нема
    Коли запитують "/metrics"
    Тоді метрик slate_storage_size_bytes немає
    І метрик slate_storage_free_bytes немає
    І метрика slate_collector_success{collector="database"} дорівнює 1

  # Надійність

  Сценарій: Одна апка зависла — метрики відповідають менш ніж за 5 с
    Дано служба "torrserver.service" працює
    І налаштовано апки "jellyfin, qbittorrent"
    І апки "jellyfin, torrserver, qbittorrent" зависли
    Коли запитують "/metrics"
    Тоді відповідь 200
    І відповідь прийшла менше ніж за 5 с
    І метрика slate_app_up{app="torrserver"} дорівнює 1
    І метрика slate_dependency_up{app="jellyfin"} дорівнює 0
    І метрик slate_torrents_active немає
    І метрик slate_downloads_active немає

  Сценарій: База відповідає — slate_collector_success для бази 1
    Коли запитують "/metrics"
    Тоді метрика slate_collector_success{collector="database"} дорівнює 1

  Сценарій: База не відповідає — 200, збирач бази 0, метрики апок на місці
    Дано служба "torrserver.service" працює
    І у TorrServer 4 активних роздач
    І база не відповідає
    Коли запитують "/metrics"
    Тоді відповідь 200
    І метрика slate_collector_success{collector="database"} дорівнює 0
    І метрик slate_jobs немає
    І метрика slate_app_up{app="torrserver"} дорівнює 1
    І метрика slate_dependency_up{app="torrserver"} дорівнює 1
    І метрика slate_torrents_active{app="torrserver"} дорівнює 4

  Сценарій: Запити раз на 15 секунд не створюють задач і не змінюють даних
    Дано у черзі 2 задачі "ping", час яких настав
    І задача "mail" завершилась успішно
    І ліміт скачувань 80 ГБ
    І запам'ятано, що лежить у базі
    Коли запитують "/metrics" 3 рази раз на 15 секунд
    Тоді метрика slate_jobs{state="queued"} дорівнює 2
    І в базі нічого не змінилось

  Сценарій: У мітках нема назв, хешів та id
    Дано налаштовано апки "qbittorrent"
    І у черзі 1 задачі "ping", час яких настав
    І у qBittorrent скачується "Секретний фільм" з хешем "0123456789abcdef0123456789abcdef01234567"
    Коли запитують "/metrics"
    Тоді відповідь 200
    І метрика slate_downloads_active дорівнює 1
    І у відповіді нема назви торента, хеша, назви з задачі й id задачі
    І мітки у відповіді лише з переліку: app, type, reason, collector, version, state, kind, result, storage

  # Дашборд і правила сповіщень (infra/monitoring)

  Сценарій: Кожна метрика дашборда й правил сповіщень є у відповіді
    Дано працюють служби "jellyfin.service, torrserver.service, qbittorrent-nox.service, prowlarr.service, flaresolverr.service, postgresql@17-main.service, slate-api.service, slate-worker.service, slate-telegram.service"
    І slate перезапустив завислий TorrServer "2026-01-01T09:00:00+00:00"
    І перевірка TorrServer завершилася "2026-01-01T09:05:00+00:00"
    І налаштовано апки "jellyfin, prowlarr, qbittorrent"
    І у TorrServer 3 активних роздач
    І ліміт скачувань 100 ГБ
    І у qBittorrent скачується торент категорії "slate" на 10 ГБ
    І тека скачувань 500 ГБ, вільно 120 ГБ
    І у черзі 1 задачі "ping", час яких настав
    І задача "ping" завершилась успішно
    Коли служба "torrserver.service" упала й піднялася 1 раз
    І запитують "/metrics"
    Тоді кожна метрика з дашборда й правил сповіщень є у відповіді
    І кожен вибір за мітками в дашборді й правилах відповідає міткам метрики

  Сценарій: Дашборд має вибір джерела й апки, а метрики апок фільтруються за вибраною
    Тоді дашборд має змінні "datasource" і "app"
    І кожен запит дашборда про апку обмежений вибраною апкою
    І дашборд показує процесор, пам'ять, диск, мережу, стан і перезапуски апки, чергу, скачування й місце

  Сценарій: Правила сповіщень є для всіх випадків і не прив'язані до каналу
    Тоді є правила сповіщень "SlateUnreachable, AppNotRunning, AppRestarted, TorrServerBusyIdle, TorrServerCheckSilent, SlateCollectorFailed, DiskSpaceLow"
    І у правилах нема каналу сповіщень
    І правила про апки мовчать, коли апки нема
    І у тексті сповіщення про перезапуск є назва апки й причина
