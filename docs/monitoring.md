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

## Prometheus

```yaml
scrape_configs:
  - job_name: slate
    static_configs:
      - targets: ["<адреса сервера>:8000"]
```

Адреса, за якою Prometheus звертається, має бути в списку дозволених імен API (`SLATE_ALLOWED_HOSTS`,
[setup.md](setup.md)).
