# Метрики: `GET /metrics`

Slate віддає в текстовому форматі Prometheus стан і ресурси своїх апок, чергу й помилки задач, зв'язки з апками,
скачування та місце на диску. Вхід не потрібен; `Host` перевіряє той самий захист API, що й решту
([setup.md](setup.md)): чужий `Host` → 403. У відповіді лише назви апок і видів задач, версія slate і числа: жодних
назв тайтлів і торентів, хешів, id, імен, шляхів, адрес і ключів.

```bash
curl http://<адреса сервера>:8000/metrics
```

Дані про апки беруться з systemd (команда `systemctl show` і cgroup служби), тому `slate-api` лишається від користувача
`slate` без нових прав. У контейнері без systemd (Docker, E2E) метрик апок і `slate_collector_success{collector="systemd"}` нема,
решта є.

## Мітка `app`

`jellyfin`, `torrserver`, `qbittorrent`, `prowlarr`, `flaresolverr`, `postgres`, `slate-api`, `slate-worker`,
`slate-telegram`.

- Рядки про апку є, лише коли її служба встановлена й не вимкнена. Нема служби чи її вимкнено — жодного рядка про
  неї. Увімкнена, але не працює — `slate_app_up 0`.
- Службу Postgres знаходять за шаблоном `postgresql@<версія>-main.service`: версію не прописано. Кілька версій —
  береться працююча.

## Метрики

| Метрика | Тип | Мітки | Що це |
|---|---|---|---|
| `slate_build_info` | gauge | `version` | версія slate, значення завжди 1 |
| `slate_server_cpu_cores` | gauge | — | кількість ядер процесора |
| `slate_server_memory_total_bytes` | gauge | — | уся оперативна пам'ять сервера |
| `slate_server_memory_available_bytes` | gauge | — | доступна оперативна пам'ять (`MemAvailable`) |
| `slate_collector_success` | gauge | `collector` | `systemd`: 1 — дані про апки зібрано, 0 — ні, без systemd рядка нема. `database`: 1 — база відповіла, 0 — ні |
| `slate_app_up` | gauge | `app` | 1 — служба працює, 0 — увімкнена, але не працює |
| `slate_app_cpu_seconds_total` | counter | `app` | процесорний час служби разом із дочірніми процесами (cgroup `cpu.stat`) |
| `slate_app_memory_bytes` | gauge | `app`, `type` | `type="anon"` — власна пам'ять; `type="file"` — файловий кеш (cgroup `memory.stat`) |
| `slate_app_disk_read_bytes_total` | counter | `app` | скільки служба прочитала з диска (`IOReadBytes` systemd) |
| `slate_app_disk_written_bytes_total` | counter | `app` | скільки служба записала на диск (`IOWriteBytes`) |
| `slate_app_network_receive_bytes_total` | counter | `app` | скільки служба отримала мережею (`IPIngressBytes`) |
| `slate_app_network_transmit_bytes_total` | counter | `app` | скільки служба передала мережею (`IPEgressBytes`) |
| `slate_app_restarts_total` | counter | `app`, `reason` | перезапуски служби, див. нижче |
| `slate_app_last_restart_timestamp_seconds` | gauge | `app`, `reason="hang"` | коли slate востаннє перезапустив завислий TorrServer (Unix-час); поки зависань не було, рядка нема |
| `slate_watchdog_last_run_timestamp_seconds` | gauge | `app="torrserver"` | коли перевірка завислого TorrServer востаннє завершилася (Unix-час) |
| `slate_jobs` | gauge | `state` | задачі, що ще не завершились: `queued` — у черзі (з тими, що чекають повтору чи свого часу), `running` — у роботі. Обидва рядки є завжди |
| `slate_jobs_finished_total` | counter | `kind`, `result` | завершені задачі за видом (`kind`) і результатом: `succeeded` чи `failed` |
| `slate_jobs_oldest_due_age_seconds` | gauge | — | скільки секунд чекає найстаріша задача в черзі, час якої вже настав; таких нема — 0 |
| `slate_dependency_up` | gauge | `app` | 1 — апка відповідає, 0 — ні |
| `slate_torrents_active` | gauge | `app="torrserver"` | активні роздачі TorrServer |
| `slate_downloads_active` | gauge | — | скачування slate, що ще качаються |
| `slate_downloads_used_bytes` | gauge | — | місце, яке займають торенти slate в qBittorrent (категорія `slate`, і скачані, і ті, що качаються) |
| `slate_downloads_limit_bytes` | gauge | — | ліміт місця для скачувань із налаштувань |
| `slate_storage_size_bytes` | gauge | `storage="downloads"` | розмір диска теки скачувань |
| `slate_storage_free_bytes` | gauge | `storage="downloads"` | вільне місце на диску теки скачувань |

Пам'ять і процесор служби без запущеного процесу (зупинена) не віддаються: є лише `slate_app_up 0` і лічильник
перезапусків.

## Диск і мережа

Лічильники ведуть cgroup і BPF-облік systemd, тож вони рахують усю службу разом із дочірніми процесами й ростуть із моменту, коли облік увімкнено (службу запущено з `IOAccounting=yes` і `IPAccounting=yes`); для Prometheus важливий приріст (`rate()`), а не саме число. Служба перезапустилася — лічильник її починається з нуля, для Prometheus це звичайне скидання.

- **Мережа включає обмін між апками всередині сервера:** облік IP не відрізняє зовнішній трафік від локального, тому запити slate до TorrServer, Jellyfin, qBittorrent, Prowlarr чи Postgres (зокрема через `127.0.0.1`) потрапляють і в `transmit` однієї апки, і в `receive` іншої. Розділення на домашню мережу й інтернет нема.
- Після `systemctl daemon-reload` (його роблять `slate install` і оновлення пакетів) systemd приблизно до хвилини віддає `[no data]` для мережі в усіх апок: рядків мережі тоді нема (не `0`), решта метрик на місці, вони повертаються самі. Postgres стоїть у спільній `system.slice` (доповнення від `slate install`), бо облік IP повертається, коли в тій самій групі стартує інша служба; екземпляр у власній групі лишався б без мережі до перезапуску ([install.md](install.md#облік-диска-й-мережі)).
- Облік для служби не ввімкнено — рядків про диск і мережу для неї нема (не `0`), решта її метрик на місці. Таких служб не лишається після `sudo slate install` і перезапуску працюючих служб ([install.md](install.md#облік-диска-й-мережі)); `slate update` доповнень не пише.
- Зупинена служба цих рядків теж не має.

## Перезапуски

- `reason="crash"` — скільки разів systemd сам підняв службу після падіння (`NRestarts`). Лічильник systemd
  обнуляється, коли службу зупинили чи перезапустили вручну: для Prometheus це звичайне скидання лічильника.
- `reason="hang"` — є лише в `torrserver`: скільки разів slate перезапустив завислий TorrServer
  ([install.md](install.md), перевірка `slate-torrserver-watch`). `NRestarts` ці перезапуски не рахує, тому
  лічильник ведеться окремо; до першого зависання він дорівнює 0.

Лічильник зависань лежить у `/var/lib/slate-torrserver-watch/metrics.json` і переживає перезапуск slate та сервера.
Його пише перевірка (від root), а читає `slate-api`, тому файл доступний усім на читання; зіпсований чи відсутній
файл читається як «зависань не було». Той самий файл тримає час останнього завершеного запуску перевірки
(`slate_watchdog_last_run_timestamp_seconds`). Він оновлюється щоразу, коли перевірка дійшла до кінця, зокрема коли
TorrServer зупинено вручну; якщо перевірка впала з помилкою, час не змінюється.

## Задачі

Метрики йдуть із таблиці `jobs` ([architecture.md](architecture.md)): задачі лишаються в ній після виконання, тож
`slate_jobs_finished_total` лише росте. Невдала спроба, після якої буде повтор, задачу в `failed` не переводить —
вона лишається в `queued`; `failed` — це остаточна невдача (спроби скінчились чи задачу покинув воркер).
`kind` — вид задачі (назва внутрішня, без назв тайтлів).

`slate_jobs_oldest_due_age_seconds` росте, коли воркер не встигає чи стоїть: задачі, що чекають повтору чи свого
часу в майбутньому, в нього не входять. Приклад сповіщення: `slate_jobs_oldest_due_age_seconds > 600`.

## Зв'язки й активні роздачі

`slate_dependency_up` — запит до самої апки: будь-яка HTTP-відповідь, окрім 5xx (навіть 401 чи 403), означає «відповідає»;
мовчання довше 2 с чи помилка сервера — 0. Перевіряються `torrserver` (завжди), `jellyfin` (задано ключ API),
`qbittorrent` (задано пароль), `prowlarr` (задано ключ API). Апку не налаштовано — рядка про неї нема, а не `0`.

`slate_torrents_active{app="torrserver"}` рахується так, як перевірка завислого TorrServer: роздачі зі станами 0–3.
TorrServer не віддав список — рядка нема (а `slate_dependency_up{app="torrserver"}` покаже, чи він взагалі живий).

## Скачування й місце

- `slate_downloads_active` і `slate_downloads_used_bytes` беруться з qBittorrent (категорія `slate`), як і в ліміті
  скачувань ([download.md](download.md)). Нема пароля qBittorrent чи він не відповів — рядків нема. Магніт без
  метаданих важить 0.
- `slate_downloads_limit_bytes` — з налаштувань у базі; база не відповіла — рядка нема.
- `slate_storage_size_bytes` і `slate_storage_free_bytes` з `storage="downloads"` — диск теки `SLATE_DOWNLOADS_DIR`
  (її має бачити `slate-api`: у `slate.env` вона спільна з worker). Теку не задано чи не прочитано — рядків нема; у compose теку монтує лише worker, тож там рядків нема.

## Надійність

- Кожне джерело (база, апки, qBittorrent, диск) має 3 с на відповідь, всі питаються одночасно: апка, що зависла,
  дає `slate_dependency_up 0` чи відсутній рядок, а `/metrics` відповідає за ці секунди, не довше.
- Запит лише читає: задач не створює й нічого в базі не змінює, тож Prometheus можна ходити раз на 15 с. Поза базою
  він робить кілька коротких запитів до самих апок (вхід у qBittorrent, список роздач TorrServer).

## Збій збирача

systemd є, але дані про служби зібрати не вдалося (`systemctl` не відповів): відповідь усе одно 200,
`slate_collector_success{collector="systemd"} 0`, метрик апок нема, а сервер і версія на місці.

База не відповіла: відповідь 200, `slate_collector_success{collector="database"} 0`, без `slate_jobs*` і
`slate_downloads_limit_bytes`, а метрики апок, зв'язки, роздачі, скачування й місце на місці.

## Підключення: Prometheus, Grafana, сповіщення

Готове лежить у `infra/monitoring/` ([на GitHub](https://github.com/vshfrost/slate/tree/main/infra/monitoring)):

| Файл | Що це |
|---|---|
| `slate-dashboard.json` | дашборд Grafana «Slate»: вибір джерела Prometheus і апки (одна, кілька чи всі); процесор, пам'ять, диск, мережа, стан і перезапуски апки, черга задач, скачування й місце |
| `slate-alerts.yml` | правила сповіщень у форматі Prometheus; каналу сповіщень у них нема |

Адреси нижче умовні: `<адреса сервера>` — IP чи ім'я сервера slate в домашній мережі.

### 1. Prometheus на тому самому сервері

1. Додай у `/etc/prometheus/prometheus.yml` фрагмент (ім'я `job_name` лишай `slate`: за ним дашборд і правила знаходять метрики):

   ```yaml
   rule_files:
     - /etc/prometheus/slate-alerts.yml

   scrape_configs:
     - job_name: slate
       scrape_interval: 15s
       static_configs:
         - targets: ["127.0.0.1:8000"]
   ```

   `127.0.0.1` API дозволяє завжди, `SLATE_ALLOWED_HOSTS` і ufw не потрібні.
2. Скопіюй `slate-alerts.yml` у `/etc/prometheus/`.
3. Перевір конфіг і правила, потім перечитай їх:

   ```bash
   promtool check config /etc/prometheus/prometheus.yml
   sudo systemctl reload prometheus
   ```

   `promtool check config` перевіряє й файл правил. Через хвилину:

   ```bash
   curl -s 'http://localhost:9090/api/v1/query?query=slate_build_info'
   ```

   У відповіді має бути `"status":"success"` і непорожній `result`.

### 2. Prometheus у Docker на тому самому сервері

З контейнера `127.0.0.1` — це сам контейнер, тож до slate треба йти адресою хоста, а API мусить її впустити.

1. У `slate.env` (`/etc/slate/slate.env`) додай ім'я, за яким контейнер звертається до хоста, і перезапусти API:

   ```bash
   SLATE_ALLOWED_HOSTS=host.docker.internal
   ```

   ```bash
   sudo systemctl restart slate-api
   ```

2. ufw пускає на порт API лише `SLATE_LAN_CIDR`, а контейнер приходить із підмережі Docker. Додай для неї правило (підмережу дивись у `docker network inspect <мережа>`; типова `172.16.0.0/12`):

   ```bash
   sudo ufw allow from 172.16.0.0/12 to any port 8000 proto tcp
   ```

3. Дай контейнеру ім'я хоста: у `docker run` — `--add-host=host.docker.internal:host-gateway`, у compose:

   ```yaml
   services:
     prometheus:
       extra_hosts:
         - "host.docker.internal:host-gateway"
   ```

4. У `prometheus.yml` цільова адреса — `host.docker.internal:8000`, решта фрагмента як у розділі 1; файл правил змонтуй у контейнер на шлях з `rule_files`:

   ```yaml
   scrape_configs:
     - job_name: slate
       static_configs:
         - targets: ["host.docker.internal:8000"]
   ```

5. Перевір конфіг тією ж командою всередині контейнера й дивись цілі на сторінці Prometheus `Status → Targets`:

   ```bash
   docker exec prometheus promtool check config /etc/prometheus/prometheus.yml
   ```

Ціль `slate` у `DOWN` із відповіддю `403` — `Host` не дозволено: ім'я в `targets` не збігається з `SLATE_ALLOWED_HOSTS`. `connection refused` чи таймаут — правило ufw.

### 3. Grafana Cloud: агент на сервері

Slate лишається закритим від інтернету: агент Grafana (Alloy) стоїть на тому самому сервері, ходить до slate на `127.0.0.1` і сам надсилає метрики в Grafana Cloud. Нічого в slate, `SLATE_ALLOWED_HOSTS` і ufw міняти не треба, вхідних портів не відкривається.

1. У Grafana Cloud: `Connections → Hosted Prometheus metrics` покаже адресу запису (`remote_write`), користувача й спосіб створити токен. Токен створює й вносить лише людина; у файлі нижче він береться зі змінної середовища, не пиши його в конфіг.
2. Постав Alloy за інструкцією Grafana Cloud (`Connections → Add new connection → Linux server`) і додай у його конфіг:

   ```alloy
   prometheus.scrape "slate" {
     targets = [{"__address__" = "127.0.0.1:8000"}]
     job_name = "slate"
     scrape_interval = "15s"
     forward_to = [prometheus.remote_write.cloud.receiver]
   }

   prometheus.remote_write "cloud" {
     endpoint {
       url = "<адреса запису з Grafana Cloud>"
       basic_auth {
         username = "<користувач з Grafana Cloud>"
         password = sys.env("GRAFANA_CLOUD_TOKEN")
       }
     }
   }
   ```

   `GRAFANA_CLOUD_TOKEN` задай у середовищі служби Alloy (`sudo systemctl edit alloy`, розділ `[Service]`, `Environment=`).
3. Перевір конфіг і перезапусти Alloy:

   ```bash
   alloy validate /etc/alloy/config.alloy
   sudo systemctl restart alloy
   ```

   Потім у Grafana Cloud, `Explore`, джерело Prometheus, запит `slate_build_info` — має бути один рядок.

### Дашборд

`Dashboards → New → Import → Upload dashboard JSON file`: вибери `slate-dashboard.json`. Угорі дашборда:

- **Prometheus** — джерело даних (його задає Grafana, у Cloud воно одне);
- **Апка** — одна з апок, кілька чи всі. Панелі «Апка» показують лише вибрані; панелі черги, скачувань і місця від вибору не залежать.

Диск і мережа рахують усю службу разом із дочірніми процесами й обмін між апками на сервері ([див. вище](#диск-і-мережа)).

### Правила сповіщень

| Правило | Спрацьовує, коли |
|---|---|
| `SlateUnreachable` | метрик slate нема 2 хв |
| `AppNotRunning` | апка не працює (`slate_app_up 0`) чи не відповідає (`slate_dependency_up 0`) 2 хв |
| `AppRestarted` | апка перезапустилася; у тексті її назва й причина (`crash` чи `hang`) |
| `TorrServerBusyIdle` | TorrServer 10 хв бере понад половину ядра, а активних роздач нема |
| `TorrServerCheckSilent` | перевірка завислого TorrServer не завершувалася понад 5 хв |
| `SlateCollectorFailed` | збирач метрик (`systemd` чи `database`) не працює 5 хв |
| `DiskSpaceLow` | вільного місця на диску скачувань менш як 10% протягом 5 хв |

Апку не встановлено чи службу вимкнено — метрик про неї нема, і її правила мовчать. Каналу у правилах нема: його (Telegram, пошту чи інший) обираєш ти.

- **Prometheus і Alertmanager:** додай `slate-alerts.yml` у `rule_files` (як у розділі 1), канал задай у Alertmanager.
- **Grafana (зокрема Cloud):** `Alerting → Alert rules → New alert rule → Import to Grafana-managed rules` (чи `Import data source-managed rules`), вибери джерело Prometheus і файл `slate-alerts.yml`; канал — у `Alerting → Notification policies` і `Contact points`.

### Перевірка

```bash
curl -s http://127.0.0.1:8000/metrics | grep -c '^slate_'
promtool check rules /etc/prometheus/slate-alerts.yml
```

Перша команда має вивести число більше нуля, друга — `SUCCESS: 7 rules found`. Тестове сповіщення дає зупинка якоїсь неважливої апки: `sudo systemctl stop flaresolverr`, через 2 хв прийде `AppNotRunning`; запусти її назад командою `sudo systemctl start flaresolverr`.

Метрики дашборда й правил перевіряє BDD-сценарій у `app/tests/acceptance/features/metrics.feature`: кожна є у відповіді `/metrics`.
