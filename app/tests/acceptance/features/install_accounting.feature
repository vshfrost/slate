# language: uk
Функціонал: slate install вмикає облік диска й мережі для кожної апки

  Передумова:
    Дано сервер Debian 13

  Сценарій: Чистий сервер — облік увімкнено для всіх апок
    Коли виконують slate install
    Тоді облік диска й мережі ввімкнено для служб "jellyfin.service, torrserver.service, qbittorrent-nox.service, prowlarr.service, flaresolverr.service, postgresql@.service, slate-api.service, slate-worker.service, slate-telegram.service"

  Сценарій: Доповнення лише вмикає облік диска й мережі
    Коли виконують slate install
    Тоді доповнення служби "jellyfin.service" містить лише рядки "IOAccounting=yes, IPAccounting=yes" у секції "Service"

  Сценарій: Postgres лягає в спільну групу system.slice, а облік вмикається, як у решти
    Коли виконують slate install
    Тоді доповнення служби "postgresql@17-main.service" містить лише рядки "Slice=system.slice, IOAccounting=yes, IPAccounting=yes" у секції "Service"
    І доповнення служби "jellyfin.service" містить лише рядки "IOAccounting=yes, IPAccounting=yes" у секції "Service"
    І доповнення служби "slate-api.service" містить лише рядки "IOAccounting=yes, IPAccounting=yes" у секції "Service"

  Сценарій: Файли служб Jellyfin і Postgres від apt не змінено
    Дано apt поставив службу "/lib/systemd/system/jellyfin.service" з текстом "[Service]\nExecStart=/usr/bin/jellyfin\n"
    І apt поставив службу "/lib/systemd/system/postgresql@.service" з текстом "[Service]\nExecStart=/usr/bin/pg_ctlcluster\n"
    Коли виконують slate install
    Тоді службу "/lib/systemd/system/jellyfin.service" не змінено
    І службу "/lib/systemd/system/postgresql@.service" не змінено
    І slate не писав файлів служб "jellyfin.service, postgresql@.service, postgresql.service" напряму
    І облік диска й мережі ввімкнено для служб "jellyfin.service, postgresql@.service"

  Сценарій: Апки вже стоять — крок установлення пропущено, а облік увімкнено
    Дано апки вже стоять, а доповнень обліку нема
    Коли виконують slate install
    Тоді прогрес містить "[2/11] PostgreSQL: уже встановлено, пропускаю"
    І прогрес містить "[11/11] Jellyfin: уже встановлено, пропускаю"
    І облік диска й мережі ввімкнено для служб "jellyfin.service, torrserver.service, qbittorrent-nox.service, prowlarr.service, flaresolverr.service, postgresql@.service, slate-api.service, slate-worker.service, slate-telegram.service"

  Сценарій: Повторний запуск нічого не змінює
    Коли виконують slate install
    І виконують slate install ще раз
    Тоді доповнення обліку не змінилися
    І друга установка не радить перезапуск

  Сценарій: slate install --slate-only теж вмикає облік
    Коли виконують установлення лише сервісів slate
    Тоді облік диска й мережі ввімкнено для служб "slate-api.service, slate-worker.service, slate-telegram.service"

  # Перезапуск

  Сценарій: Апки, що працюють, не перезапускаються, а установлення каже, які служби перезапустити
    Дано служби працюють без обліку: "jellyfin.service, torrserver.service"
    Коли виконують slate install
    Тоді жодну службу не перезапущено
    І установлення радить перезапустити служби "jellyfin.service, torrserver.service"

  Сценарій: Службу Postgres називають за повною назвою екземпляра
    Дано Postgres працює як "postgresql@17-main.service" без обліку
    Коли виконують slate install
    Тоді жодну службу не перезапущено
    І установлення радить перезапустити служби "postgresql@17-main.service"

  Сценарій: Служби не запущені — перезапуск не потрібен
    Коли виконують slate install
    Тоді облік диска й мережі ввімкнено для служб "jellyfin.service"
    І установлення не радить перезапуск

  Сценарій: Службу перезапустили — наступне установлення мовчить
    Дано служби працюють без обліку: "jellyfin.service"
    Коли виконують slate install
    І службу "jellyfin.service" перезапустили
    І виконують slate install ще раз
    Тоді облік диска й мережі ввімкнено для служб "jellyfin.service"
    І друга установка не радить перезапуск

  # Після daemon-reload (його робить і сам slate install) облік тимчасово віддає [no data]

  Сценарій: Postgres ще у старій групі — установлення радить перезапустити саме його екземпляр
    Дано Postgres працює як "postgresql@17-main.service" у групі "system-postgresql.slice" з обліком
    І служби працюють з обліком: "jellyfin.service"
    Коли виконують slate install
    Тоді жодну службу не перезапущено
    І установлення радить перезапустити служби "postgresql@17-main.service"

  Сценарій: Postgres уже в system.slice, а мережа тимчасово [no data] — поради нема
    Дано Postgres працює як "postgresql@17-main.service" у групі "system.slice" з обліком
    Коли виконують slate install
    Тоді установлення не радить перезапуск

  Сценарій: Інші служби після daemon-reload віддають [no data] — перезапускати їх не радить
    Дано служби працюють з обліком: "jellyfin.service, torrserver.service, qbittorrent-nox.service, prowlarr.service, flaresolverr.service"
    Коли виконують slate install
    Тоді установлення не радить перезапуск

  Сценарій: Облік не діє ([not set]) — порада є, як і раніше
    Дано служби працюють без обліку: "jellyfin.service"
    Коли виконують slate install
    Тоді установлення радить перезапустити служби "jellyfin.service"

  Сценарій: Postgres перезапустили після установлення — він у system.slice і наступне установлення мовчить
    Дано Postgres працює як "postgresql@17-main.service" у групі "system-postgresql.slice" з обліком
    Коли виконують slate install
    І службу "postgresql@17-main.service" перезапустили
    І виконують slate install ще раз
    Тоді друга установка не радить перезапуск
