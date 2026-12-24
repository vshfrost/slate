# Реліз

## Випустити

1. Онови `main` і постав тег `vX.Y.Z` (кандидат — `vX.Y.Z-rcN`; інші форми збірка відхиляє):
   `git tag v0.1.0-rc1 origin/main && git push origin v0.1.0-rc1`
2. Workflow `Release` (`.github/workflows/release.yml`) проганяє весь CI. Впав — релізу немає.
3. Далі він збирає архів, перевіряє його й створює GitHub Release з `slate-server-<версія>-linux-amd64.tar.gz` і
   `SHA256SUMS`. Тег з `-rc` дає pre-release, а версію записано як `0.1.0rc1`.

Версія береться лише з тегу; `version = "0.0.0"` в `app/pyproject.toml` не міняй.

## Поставити з релізу

Потрібен Linux amd64 (перевіряється на Debian 13). Мережа потрібна лише щоб завантажити два файли.

```bash
sha256sum -c SHA256SUMS
tar -xzf slate-server-<версія>-linux-amd64.tar.gz
cd slate-server-<версія>-linux-amd64
sudo ./install.sh
slate --version
```

- Версія стає в `/opt/slate/releases/<версія>`, `/opt/slate/current` і `/usr/local/bin/slate` вказують на неї.
- Повторний запуск тієї самої версії її не перебудовує; старі версії лишаються. `./install.sh --no-switch` лише ставить версію поруч
  (`current` і `/usr/local/bin/slate` не чіпає): так її викликає `slate update`. `SLATE_ROOT` замінює `/opt/slate` (для тестів).
- PostgreSQL, ffmpeg, інші сервіси й systemd-юніти `install.sh` не ставить: юніти ставить `slate install` ([install.md](install.md)).

## Оновити

```bash
sudo slate update                    # остання версія (не RC: GitHub не вважає її «останньою»)
sudo slate update --version 0.2.0    # конкретна версія, зокрема старіша чи 0.3.0rc1
```

1. Бере версію з останнього релізу GitHub (`vshfrost/slate`) і порівнює зі встановленою (`current`). Не новіша — друкує «оновлень немає».
   `--version` ставить вказану й тоді, коли вона старіша; та сама, що стоїть, — «оновлень немає».
2. Завантажує `slate-server-<версія>-linux-amd64.tar.gz` і `SHA256SUMS`. Сума не збігається — оновлення скасовано, нічого не змінено.
3. Ставить версію поруч: `install.sh --no-switch` кладе її в `/opt/slate/releases/<версія>`, не чіпаючи `current`.
4. Перемикає `current` на нову версію атомарно (нове посилання, потім `rename` поверх старого).
5. Перезапускає `slate-migrate` (міграції й початкові користувачі), потім `slate-api`, `slate-worker`, `slate-telegram` (`try-restart`:
   сервіс, що не працював, не стартує).
6. Міграція чи перезапуск після неї впали — `current` повертається на попередню версію, сервіси перезапускаються на старій. Тека, яку поставив
   цей запуск, видаляється; та, що стояла раніше (`--version` старої збереженої), лишається. Міграції бази назад **не** відкочуються.
7. Після успіху лишаються нова (активна) і найновіша з решти версій; старші видаляються.

- Код виходу 0 — оновлено або «оновлень немає»; 1 — будь-яка відмова (текст у stderr). Версію, що впала, повторюй після виправлення релізу.
- Потрібні root і мережа до `api.github.com` та `github.com`. Сервіси ставить `slate install`, не `update`: нові юніти systemd оновлення не пише: після оновлення зі старішої версії запусти `slate install`, щоб з'явилися `slate-address.timer` і облік диска й мережі апок (доповнення systemd, див. [install.md](install.md#облік-диска-й-мережі)).
- Не встановлено через `install.sh` (нема `/opt/slate/current`) — `slate update` відмовляє.
- Після оновлення запусти `sudo slate doctor`: він перевірить служби, ревізію бази й зв'язки ([doctor.md](doctor.md)); нічого не змінює.

## Поставити сервіси

Повний список кроків, портів і закріплених версій — [install.md](install.md). Нижче — частина про процеси slate (`slate install --slate-only` ставить лише її). Після `install.sh`, від root:

```bash
sudo slate install --channel telegram   # свій бот; без --channel — з наявного slate.env, інакше лише борда
sudoedit /etc/slate/slate.env
sudo systemctl start slate-api slate-worker slate-telegram
```

- Створює системного користувача `slate` (без входу й домашньої теки) і `/etc/slate/slate.env` із правами 0600. Наявний
  `slate.env` не змінюється, зокрема коли `--channel` інший.
- Пише `/etc/systemd/system/slate-{api,worker,telegram,migrate,address,torrserver-watch}.service`, `slate-address.timer` і `slate-torrserver-watch.timer`, перечитує юніти й
  вмикає `slate-api`, `slate-worker`, `slate-address.timer`, `slate-torrserver-watch.timer` та, лише для каналу `telegram`, `slate-telegram`. Служби не
  запускає: спершу заповни `slate.env` (`SLATE_DATABASE_URL` і поля каналу, див. `infra/.env.example`). Запускає лише
  таймери адреси (див. [stream.md](stream.md)) і перевірки TorrServer (див. [install.md](install.md#завислий-torrserver)).
- `slate-migrate` — разовий (`oneshot`): міграції, потім початкові користувачі з `SLATE_BOOTSTRAP_USERS`. Кожен сервіс
  вимагає його (`Requires=`/`After=`), тож він іде першим. Після нової версії: `systemctl restart slate-migrate slate-api slate-worker`.
- Сервіси працюють від `slate`, читають `/etc/slate/slate.env` і перезапускаються при падінні (`Restart=on-failure`).
  API слухає `127.0.0.1:8000`, поки `slate setup` не відкриє його для домашньої мережі (`SLATE_API_HOST=0.0.0.0`, [setup.md](setup.md)); змінюють `SLATE_API_HOST` і `SLATE_API_PORT` у `slate.env`.
- Крок 1 пише й доповнення `IOAccounting=yes` та `IPAccounting=yes` для служб усіх апок (`/etc/systemd/system/<служба>.d/10-slate-accounting.conf`), щоб `/metrics` показував диск і мережу ([monitoring.md](monitoring.md)); перезапуску служб він не робить, див. [install.md](install.md#облік-диска-й-мережі).
- Повторний запуск безпечний: юніти перезаписуються тим самим текстом, користувач і `slate.env` лишаються.
- Без `--slate-only` `slate install` ще ставить PostgreSQL, ffmpeg, Prowlarr, qBittorrent та інші сервіси й дописує пароль бази в `slate.env`.

## Зібрати й перевірити локально

Linux x86_64, curl, Node.js з npm (збирає борду), Docker і мережа (GitHub, PyPI, npm):

```bash
infra/release/bundle.sh 0.1.0
infra/release/check-bundle.sh dist/slate-server-0.1.0-linux-amd64.tar.gz
infra/release/check-install.sh dist/slate-server-0.1.0-linux-amd64.tar.gz
infra/release/check-units.sh dist/slate-server-0.1.0-linux-amd64.tar.gz   # потрібна мережа: ставить systemd для systemd-analyze verify
```

В архіві: wheel slate (з готовою бордою в `bootstrap/board`, [web.md](web.md)) і wheelhouse залежностей за `uv.lock`, `requirements.txt` з хешами, Python (у Debian 13 лише 3.13),
статичний `uv`, `install.sh`, `VERSION`, `LICENSE` (якщо є в репо). Версії `uv` і Python задано в `infra/release/bundle.sh`:
Python міняй разом з `infra/docker/app.Dockerfile`.
