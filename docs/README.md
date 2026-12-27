# Документація

Локальна перевірка — `infra/ci/check.sh` (≤ ~2 хв, лише змінені файли); повний набір запускає CI (`infra/ci/ci.sh`). Скрипти збірки релізу — `infra/release/`.

- [testing.md](testing.md) — види тестів (Unit, BDD, E2E), який тест писати, куди класти й у який job CI він іде, фейки, команди, test-first і що йде в `test:` коміт, а що в коміти з кодом.
- [architecture.md](architecture.md) — рішення: черга задач і воркер, розклад.
- [search.md](search.md) — пошук із чату й з борди: два способи пошуку (вибраний тайтл і текст), вибір тайтла в Telegram перед пошуком, потік, повторний запит, хід пошуку окремим повідомленням, правила видачі, API борди, відзнаки, каталог назв (Jellyfin), налаштування Prowlarr.
- [stream.md](stream.md) — «▶️ Стрім»: файли `.strm`, Jellyfin, замір швидкості, налаштування.
- [download.md](download.md) — «⬇️ Скачати»: ліміт місця, категорія qBittorrent, видалення.
- [remux.md](remux.md) — авторемукс скачаного: умови, смуга worker, налаштування, Dolby Vision.
- [now.md](now.md) — `/now`: стріми й скачування одним списком, самооновлення, прибирання.
- [waitlist.md](waitlist.md) — лист очікування: «⏳ Чекати», `/wait`, перевірка за розкладом, кнопки повідомлення, борда (знайдене, значок «з листа»).
- [watched.md](watched.md) — `/watched` з історії Jellyfin, нотатки, перенесення старих `views`, `/log` — журнал додавань, твір і постер у журналі.
- [played.md](played.md) — вебхук Jellyfin: що пишеться в історію переглянутого, секрет, тіло запиту.
- [jellyfin-play.md](jellyfin-play.md) — як відкрити тайтл у веб-клієнті Jellyfin, знайти його id і дізнатися про перекодування (`PlaybackInfo`).
- [torrent-file.md](torrent-file.md) — свій `.torrent`: API, етапи заміру, порада, «Виріши за мене», прибирання.
- [import.md](import.md) — `python -m bootstrap.import_legacy`: перенесення даних torrserver-agent.
- [series.md](series.md) — неповні серіали й `/series`: оновлення роздачі, мертві роздачі.
- [setup.md](setup.md) — `slate setup`: майстер налаштування (мережа, теки, ufw, Jellyfin і користувач `tv`, кришка ноутбука, запуск служб), `slate tv`, `slate prowlarr`, `slate.env`, налаштування в базі, відповіді з файлу, як додати крок.
- [monitoring.md](monitoring.md) — `GET /metrics`: стан, процесор і пам'ять апок та сервера для Prometheus, перезапуски (падіння й зависання TorrServer), черга й помилки задач, зв'язки з апками, активні роздачі, скачування й місце, збій збирача; підключення Prometheus і Grafana Cloud, дашборд і правила сповіщень (`infra/monitoring/`).
- [doctor.md](doctor.md) — `slate doctor`: перевірка служб, бази й зв'язків після `setup` чи `update`, попередження й проблеми, коди виходу.
- [install.md](install.md) — `slate install`: що ставиться, звідки, порти, закріплені суми, помилки й повтор, пароль бази.
- [release.md](release.md) — як випустити реліз за тегом `v*`, поставити slate з архіву й оновити його (`slate update`).
- [chat.md](chat.md) — канал чату (`SLATE_CHAT_CHANNEL`, необов'язковий: без нього лише борда): свій бот Telegram, перехід з notificator, вхід, ролі, `Messenger`, налаштування, як додати дію.
- [adapters.md](adapters.md) — як додати зовнішній сервіс: порт, адаптер, фейки, тести.
- [prowlarr-board.md](prowlarr-board.md) — Prowlarr з кабінету борди: проксі на окремому порту, доступ із сигналом борди (3 хв), вхід без другого входу, WebSocket, запасний шлях.
- [qbittorrent-board.md](qbittorrent-board.md) — qBittorrent з кабінету борди: що дозволено (черга, пауза, швидкість), решта — відмова сервера; той самий доступ із сигналом, що для Prowlarr.
- [web.md](web.md) — веб-борда: каркас `web/`, адреси, стани розділів, звідки сервер бере борду, запуск і перевірка.
- [web-board/](web-board/README.md) — цільовий вигляд борди для [#216](https://github.com/vshfrost/slate/issues/216): прототип, токени, поведінка й відмінності від прототипу.
- `agent-training/` — приклади змерджених PR цього репо (тека може ще не існувати).
