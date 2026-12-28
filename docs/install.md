# `slate install`

Ставить на Debian 13 (amd64) усе, що потрібно slate, по одному кроку, з прогресом (`[3/11] FFmpeg`, див. «Вивід»). Від root, після `install.sh` (див. [release.md](release.md)):

```bash
sudo slate install                      # без каналу: лише борда, Telegram підключає `slate setup telegram`
sudo slate install --channel telegram   # свій бот; без --channel — з наявного slate.env
```

Готове пропускається, тож команду можна запускати щоразу, коли щось пішло не так.

Без `--channel` канал береться з наявного `slate.env`; його нема чи `SLATE_CHAT_CHANNEL` порожній — зовнішнього каналу нема: новий файл має закоментований `# SLATE_CHAT_CHANNEL=` без полів каналу, вмикаються лише `slate-api`, `slate-worker`, `slate-address.timer` і `slate-torrserver-watch.timer`, а `slate-telegram` вимкнено. Наявне встановлення з `SLATE_CHAT_CHANNEL=telegram` після оновлення нічого не міняє. З `SLATE_CHAT_CHANNEL=notificator` команда нічого не змінює й радить `slate setup telegram` ([chat.md](chat.md#перехід-з-notificator)).

## Вивід

У терміналі (stdout — tty, `TERM` не `dumb`) поки крок триває, рядок анімується: `⠹ [3/11] FFmpeg`. Коли крок завершився, на його місці лишається один рядок: `[3/11] FFmpeg: готово`, `[3/11] FFmpeg: пропущено` (уже встановлено) або `[6/11] ufw: помилка`. Відсотків і часу до кінця нема.

Крок упав або натиснуто Ctrl+C — анімація зупиняється, рядок лоадера стирається, курсор повертається; текст помилки друкується під рядком «помилка».

Вивід у файл, pipe чи CI — без анімації й керівних символів, звичайні рядки: `[3/11] FFmpeg: встановлюю`, потім `готово`, або `[3/11] FFmpeg: уже встановлено, пропускаю`.

## Що ставиться

| № | Крок | Звідки | Порт | Як перевіряється, що готово |
|---|---|---|---|---|
| 1 | Користувач `slate`, `/etc/slate/slate.env`, юніти slate, `slate-address.timer` (стежить за IP сервера, [stream.md](stream.md)) і `slate-torrserver-watch.timer` (перезапускає завислий TorrServer, див. нижче); доповнення обліку диска й мережі для служб усіх апок (див. «Облік диска й мережі») | код slate (див. release.md) | — | виконується щоразу, безпечний до повтору |
| 2 | PostgreSQL, роль і база `slate` | пакет `postgresql` | 5432 | пакет є й у `slate.env` є `SLATE_DATABASE_URL` |
| 3 | FFmpeg | пакет `ffmpeg` | — | пакет є |
| 4 | MKVToolNix | пакет `mkvtoolnix` | — | пакет є |
| 5 | qbittorrent-nox + `qbittorrent-nox.service` (`UMask=0002`); користувач `slate` входить до групи `qbittorrent` | пакет `qbittorrent-nox` | 8080 або вільний (див. «Порти») | пакет є, юніт збігається з очікуваним, `slate` у групі |
| 6 | ufw (лише пакет; правила додає `slate setup` без питання, ufw не вмикає) | пакет `ufw` | — | пакет є |
| 7 | TorrServer + `torrserver.service` | GitHub releases YouROK/TorrServer | 8090 | `/opt/slate/services/torrserver/VERSION` = закріплена версія |
| 8 | Prowlarr + `prowlarr.service` | GitHub releases Prowlarr/Prowlarr | 9696 | так само |
| 9 | FlareSolverr + `flaresolverr.service`; перед ним пакети `xvfb`, `libdrm2`, `libwayland-server0`, `libxcb1`, `libnss3`, `fontconfig-config` | GitHub releases FlareSolverr/FlareSolverr + apt | 8191 | так само, і всі шість пакетів є |
| 10 | dovi_tool в `/usr/local/bin` | GitHub releases quietvoid/dovi_tool | — | так само |
| 11 | Jellyfin | apt-репозиторій `repo.jellyfin.org` (Suites `trixie`) | 8096 | пакет `jellyfin` |

Крок 9 ставить пакети **до** запуску сервісу: Chrome із FlareSolverr запускається через Xvfb і без `libxcb1`, `libdrm2`, `libwayland-server0` не стартує («error while loading shared libraries»), решту бібліотек архів приносить сам; без `libnss3` (потрібен `libsoftokn3.so`) Chrome падає на HTTPS-сайтах; без `fontconfig-config` падає рендерер Chrome («Unable to receive message from renderer»). Пакет не встановився — крок падає до завантаження архіву й юніта, сервіс не запускається, `VERSION` не пишеться; повторний `sudo slate install` продовжує з цього кроку. Якщо FlareSolverr уже стояв, а пакета бракує, повтор доставляє його й **перезапускає** `flaresolverr.service` (`systemctl restart`); коли все на місці, крок пропускається без перезапуску. Нова версія FlareSolverr: перевір `ldd` для `_internal/chrome/chrome` (з `LD_LIBRARY_PATH=_internal`) у чистому `debian:13` і онови список у `app/application/install/steps.py`. `ldd` нестачі `libnss3` не показує (бібліотеку Chrome довантажує сам), тому перевіряй справжнім запитом: `curl -s -X POST localhost:8191/v1 -H 'Content-Type: application/json' -d '{"cmd":"request.get","url":"https://example.com","maxTimeout":60000}'` — у відповіді має бути `"status":"ok"`, а не помилка запуску Chrome.

Крок 5: `UMask=0002` робить нові теки й файли qBittorrent доступними на запис його групі (разом із setgid-текою скачувань `2775` це дає `slate` створювати файл поруч і замінювати наявний — так працює авторемукс роздач у власній теці, див. [remux.md](remux.md)). Користувача `slate` додає до групи `usermod -aG qbittorrent slate`: інші його групи не змінюються, повтор нічого не робить. Група додається **до** запуску сервісу; не вдалося — крок падає («не вдалося додати користувача slate до групи qbittorrent…»), юніт не пишеться, повторний `sudo slate install` продовжує з цього кроку. Старий юніт без `UMask` крок теж доробляє. Групи читаються при запуску процесу: після першого `install` перезапусти служби slate (`slate setup` робить це в кроці `launch`). Уже скачані файли не чіпаються. `--slate-only` групи не торкається.

Крок 11 додає ключ `/etc/apt/keyrings/jellyfin.asc` і `/etc/apt/sources.list.d/jellyfin.sources`.

`slate install` лише ставить сервіси; налаштовує їх і запускає служби slate `slate setup` ([setup.md](setup.md)): у кінці він показує адресу, логін і пароль для телевізора, загублений пароль повертає `sudo slate tv`.

## Закріплені версії й суми

Версії, адреси й SHA-256 лежать у `app/application/install/artifacts.py`. Файл завантажується в пам'ять, сума звіряється **до** будь-якої зміни на диску: не збіглася — крок падає, користувач, файли й юніт цього сервісу не створюються. Ключ репозиторію Jellyfin закріплено так само. Нова версія: скачай реліз, `sha256sum`, зміни версію, адресу й суму разом.

Бінарники лежать у `/opt/slate/services/<ім'я>/`, дані — у `/var/lib/<ім'я>`; кожен сервіс працює від свого системного користувача (`torrserver`, `prowlarr`, `flaresolverr`, `qbittorrent`). Файл `VERSION` пишеться **останнім**, тому перерваний крок не вважається готовим і повториться.

## Порти

Перед першою зміною перевіряються порти кроків, що ще не готові (`ss -ltnp`). Порт слухає чужий процес — установлення зупиняється, нічого не змінивши, і називає порт, сервіс і процес (`nginx`, pid 412). Процес самого сервісу (наприклад, `TorrServer` на 8090 після перерваного кроку) не заважає. Порт кроку, який уже готовий, не перевіряється.

Виняток — веб-інтерфейс qBittorrent. На новому встановленні це 8080, а якщо його слухає чужий процес (не `qbittorrent-nox`) — перший вільний порт від 8081, не зайнятий іншими службами slate (зокрема ще не запущеними й заданими в `slate.env`: `SLATE_API_PORT`, `SLATE_PROWLARR_PROXY_PORT`, `SLATE_QBIT_PROXY_PORT`); `install` каже, який. Чужу програму на 8080 він не чіпає. Порт записується в `SLATE_QBIT_PORT` у `slate.env` і в `--webui-port` юніта, далі не змінюється: повторний `install` бере записаний (без запису — з наявного юніта), а якщо його зайняв чужий процес і крок ще не готовий, зупиняється, як для інших портів.

## Помилка кроку й повтор

Крок упав — установлення зупиняється з повідомленням «Крок 6 з 11 «ufw» не вдався: …». Уже готові кроки лишаються. Усуни причину й повтори `sudo slate install`: готове пропуститься, робота продовжиться з кроку, що впав. У повідомленні немає виводу команд і паролів.

## Пароль бази

Крок 2 створює роль і базу `slate`. Пароль генерується на сервері (`secrets.token_urlsafe`), передається в `psql` через stdin, а потім записується лише в `/etc/slate/slate.env` (права 0600) як `SLATE_DATABASE_URL`. Ні в прогрес, ні в аргументи команд, ні в повідомлення про помилку він не потрапляє. Якщо `SLATE_DATABASE_URL` у файлі вже є, роль і пароль не чіпаються. Роль `slate`, що існувала без цього рядка, отримує новий пароль.

## `--slate-only`

`slate install --slate-only` — лише крок 1 (користувач, `slate.env`, юніти slate), без мережі й apt. Його використовує `infra/release/check-units.sh`. Юніти вмикає, але не запускає (їх перезапускає `slate setup` наприкінці, крок `launch`); єдиний виняток — `slate-address.timer` і `slate-torrserver-watch.timer`, вони стартують одразу (див. release.md).

## Завислий TorrServer

Бібліотека TorrServer іноді зациклюється й тримає процесор, хоча нічого не качає й не віддає; `Restart=on-failure` не допомагає, бо процес не падає. `slate-torrserver-watch.timer` (через 2 хв після старту й далі щохвилини) запускає `python -m bootstrap.watch_torrserver` від root і перезапускає `torrserver.service` (`systemctl try-restart`), коли виконано все разом:

- процес TorrServer бере щонайменше половину ядра (`BUSY_CORES = 0.5`) кожну хвилину протягом 5 хв (`BUSY_FOR`); навантаження — приріст процесорного часу з `/proc/<pid>/stat` за хвилину між запусками;
- у списку роздач TorrServer (`POST /torrents`, `list`) жодної активної: стан 0–3 (додано, метадані, прогрів, віддає). Стрім, прогрів і перевірка пошуку роблять роздачу активною; закрита й лише в базі — ні;
- перед самим перезапуском список питається ще раз: роздача ожила — перезапуску нема.

Усе інше скидає відлік 5 хв: є активна роздача, навантаження впало нижче половини ядра, TorrServer не віддав список (невідомо, чи хтось дивиться), службу зупинено чи перезапущено. Зупинену вручну службу таймер не запускає. Перезапуск не чіпає базу TorrServer: збережені роздачі лишаються у списку. 5 хв і половина ядра — початкові значення, на інших серверах не міряні (у простої вся тестова VM брала ~0,05 ядра, із завислим TorrServer ~1,5); міняються в `app/application/torrserver_watch.py`.

Кожен перезапуск пишеться в журнал: `journalctl -u slate-torrserver-watch.service`, рядок «TorrServer завис: 1.5 ядра процесора 5 хв 0 с поспіль, активних роздач нема; перезапускаю torrserver.service» (причина, навантаження, тривалість). Відлік лежить у `/var/lib/slate-torrserver-watch/state.json`; кількість зависань і час останньої перевірки — у `metrics.json` поруч, їх показує `GET /metrics` ([monitoring.md](monitoring.md)).

Права: перевірка працює від root окремим юнітом, як `slate-address`. `slate-api` і `slate-worker` лишаються від користувача `slate` без sudo, polkit і додаткових прав — керувати службами вони не можуть. `slate install` ставить таймер і на новий сервер, і поверх наявної версії (юніти замінюються тим самим текстом, повтор нічого не змінює); після `slate update` зі старішої версії запусти `slate install` ще раз.

## Облік диска й мережі

Крок 1 щоразу (на новому сервері й поверх наявного, навіть коли кроки апок пропущено) пише доповнення systemd `/etc/systemd/system/<служба>.d/10-slate-accounting.conf` з двома рядками секції `[Service]`: `IOAccounting=yes` і `IPAccounting=yes`. Вони дають `/metrics` диск і мережу кожної апки ([monitoring.md](monitoring.md)). Доповнення є для `jellyfin.service`, `torrserver.service`, `qbittorrent-nox.service`, `prowlarr.service`, `flaresolverr.service`, шаблону `postgresql@.service` (діє на екземпляр будь-якої версії, наприклад `postgresql@17-main`) і служб slate. Доповнення Postgres, крім обліку, ще містить `Slice=system.slice`: екземпляр сам стоїть у `system-postgresql.slice`, а після `daemon-reload` облік IP у службі повертається, коли в тій самій групі стартує інша служба (у `system.slice` це щохвилини робить `slate-torrserver-watch`); без спільної групи мережа Postgres не поверталась би без перезапуску. `Slice=` діє лише з перезапуску служби. Файли служб Jellyfin і Postgres, які поставив apt, `slate install` не змінює: лише додає доповнення, тож оновлення пакетів їх не затре. Доповнення для Jellyfin і Postgres лягають і до їхнього встановлення. Повторний запуск пише той самий текст.

`slate install` апки **не перезапускає**. systemd вмикає облік лише з (пере)запуску служби, тому наприкінці команда питає в systemd, чи діє облік у працюючих службах, і для тих, де не діє, друкує команду: «Перезапусти, коли зручно: `sudo systemctl restart jellyfin.service torrserver.service`». Для Postgres порада є й тоді, коли екземпляр ще працює у старій групі `system-postgresql.slice`: команда радить перезапустити саме його екземпляр (наприклад `postgresql@17-main.service`). Після `daemon-reload` (його робить і сам `slate install`, і оновлення пакетів) systemd приблизно до хвилини віддає `[no data]` для мережі в усіх апок; це не привід перезапускати, поради для таких служб нема, так само для Postgres уже в `system.slice`. Нічого працюючого без обліку нема (служби щойно поставлено чи вже перезапущено) — підказки нема. Поки службу не перезапущено, `/metrics` не має для неї рядків про диск і мережу. `slate update` служб systemd не змінює, тому на сервері, де slate оновили зі старішої версії, виконай `sudo slate install`.

## Перевірка

Тести: BDD `app/tests/acceptance/features/install_accounting.feature` (облік), `app/tests/unit/application/test_install_plan.py`, `test_install_loader.py` (лоадер), `test_service_unit_templates.py`, `test_envfile.py` і BDD `app/tests/acceptance/features/install_all_*.feature` (фейковий `Host`). Справжній `LinuxHost` (apt, systemd, `ss`, завантаження) на чистому Debian 13 у CI не ганяється: перший запуск на сервері перевіряє людина.
