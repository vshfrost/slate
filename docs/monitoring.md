# Метрики: `GET /metrics`

Slate віддає стан і ресурси своїх апок у текстовому форматі Prometheus. Вхід не потрібен; `Host` перевіряє той самий
захист API, що й решту ([setup.md](setup.md)): чужий `Host` → 403. У відповіді лише назви апок, версія slate і числа:
жодних назв тайтлів, імен, шляхів, адрес і ключів.

```bash
curl http://<адреса сервера>:8000/metrics
```

Дані про апки беруться з systemd (команда `systemctl show` і cgroup служби), тому `slate-api` лишається від користувача
`slate` без нових прав. У контейнері без systemd (Docker, E2E) метрик апок і показника `slate_collector_success` нема,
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
| `slate_collector_success` | gauge | `collector="systemd"` | 1 — дані про апки зібрано, 0 — ні. Без systemd рядка нема |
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

## Збій збирача

systemd є, але дані про служби зібрати не вдалося (`systemctl` не відповів): відповідь усе одно 200,
`slate_collector_success{collector="systemd"} 0`, метрик апок нема, а сервер і версія на місці.

## Prometheus

```yaml
scrape_configs:
  - job_name: slate
    static_configs:
      - targets: ["<адреса сервера>:8000"]
```

Адреса, за якою Prometheus звертається, має бути в списку дозволених імен API (`SLATE_ALLOWED_HOSTS`,
[setup.md](setup.md)).
