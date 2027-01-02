# Контракт API нового інтерфейсу

Точні назви для нових полів, викликів, адрес і таблиць. У дужках — задача, яка це додає. Чинні поля лишаються до SL-283. `null` означає «невідомо», порожній список — «перевірено, нічого немає». Помилки — стандартне тіло slate.

Не віддавати ніколи: посилання на завантаження роздачі, hash роздачі з видачі пошуку, ключі, паролі, `passkey`, `sid`.

## Колекція

`GET /board/titles` — нові необовʼязкові параметри (SL-232). Без них відповідь така, як зараз.

| Параметр | Значення |
|---|---|
| `kind` | `movie`, `tv` |
| `period` | `from2020`, `2010s`, `2000s`, `before2000` |
| `availability` | `ready` (`available`), `downloading` (качається без проблеми), `problem` (є `problem`), `unavailable` (нічого з цього) |
| `quick` | `unwatched` (не переглянуто й не розпочато), `new_episodes`; далі `continue` (SL-277), `want` (SL-279) |
| `sort` | `relevance`, `added`, `title`, `year`, `last_played`. Не задано → чинний порядок |
| `genre` | основний жанр із [genres.md](genres.md), наприклад `Science Fiction` (SL-236) |

- `title` — за українською абеткою від А; `added`, `year`, `last_played` — найновіші першими, без значення — в кінці. Останній ключ завжди `id`.
- Різні параметри поєднуються через «і» й діють разом із чинними `q` і `filter`. Невідоме значення → 422.

Тайтл у відповіді дістає:

| Поле | Тип |
|---|---|
| `kind` | `"movie"`, `"tv"` або `null` (SL-232) |
| `progress` | [прогрес](#прогрес) або `null` (SL-277) |
| `want` | `bool` або `null`, коли тайтл без твору (SL-279) |

`GET /board/genres` → `{"items": ["Action", …]}`: лише основні жанри, що є в колекції, за абеткою (SL-236).

## Каталог

`GET /board/catalog?query=…&group=series` (SL-238). Без `group` відповідь така, як зараз.

```json
{"title": "Архів", "season": 67, "items": [
  {"tmdb_id": 1, "kind": "tv", "title": "Архів", "year": 1990, "poster": null,
   "in_collection": true, "in_waitlist": false, "seasons": 145}
]}
```

`title` — запит без номера сезону; `season` — розпізнаний номер або `null`; `seasons` — кількість сезонів, `null` для фільму й невідомої.

`GET /board/catalog/seasons?tmdb_id=…&group=series` (SL-238):

```json
{"status": "ok", "items": [
  {"season": 1, "episodes": 10, "upcoming": false, "in_collection": true, "in_waitlist": false}
]}
```

`status`: `ok`, `none` (каталог відповів, сезонів немає), `catalog_down`. Сезони — за зростанням номера.

## Видача версій

`GET /board/searches/<id>`, рядок версії (`Row`):

| Поле | Тип | Задача |
|---|---|---|
| `facts` | `{"video": {"codec", "width", "height", "hdr"}, "audio": [{"language", "title", "channels"}], "subtitles": [{"language", "format"}]}` або `null`, коли файл не прочитано | SL-241 |
| `episodes` | `{"have": 6, "total": 10, "source": "files"}` або `null`; `total` може бути `null`; `source` — `files` чи `name` | SL-241 |
| `languages` | коди мов, які вдалося встановити: спершу мови з налаштувань у їхньому порядку | SL-242 |
| `language_state` | `confirmed`, `likely`, `unknown` | SL-242 |
| `facts.audio[].state` | `confirmed`, `likely`, `unknown` | SL-242 |
| `tracker` | назва трекера | SL-244 |
| `page_url` | сторінка роздачі на трекері або `null` | SL-244 |
| `speed_source` | `measured`, `estimated` (за сідерами) або `null` | SL-245 |
| `measured_at` | час заміру або `null` | SL-245 |
| `long_check` | `idle`, `running`, `done`, `failed` | SL-245 |

Відповідь цілком:

| Поле | Тип | Задача |
|---|---|---|
| `hidden` | `{"no_language": 3, "few_seeders": 5}` — скільки версій сховано й чому | SL-242 |
| `versions` | усі придатні рядки одним списком, найкращі першими | SL-246 |
| `recommendation` | `{"n", "action", "reason_code", "reason", "better"}` або `null` | SL-247 |

- `recommendation.n` — номер рядка; `action` — `stream` чи `download`; `reason` — готове речення українською.
- `reason_code`: `speed_ok` (можна дивитися без завантаження), `download_better` (краще спершу завантажити).
- `better` — краща версія, яку зараз додати не можна: `{"n", "reason_code", "reason", "missing_bytes"}` або `null`. Її `reason_code`: `no_space`, `downloads_down`, `unread`. `missing_bytes` — лише для `no_space`.
- `recommendation` = `null` → `message` пояснює чому.

`POST /board/searches/<id>/rows/<n>/check` → 202 `{"status": "checking"}`: «Перевірити довше». Повтор під час перевірки → та сама відповідь, другої перевірки немає (SL-245).

`POST /board/searches/<id>/rows/<n>` з `action: "stream"`, коли замір застарів і після нового швидкості бракує → 409, `code: "speed_dropped"`; нічого не додано (SL-245).

## Автопошук

| Виклик | Зміна |
|---|---|
| `POST /board/waitlist` | приймає ще `season` (число) і `conditions` (`resolutions`, `ranges`, `sources`, `languages`, `auto_add`), обидва необовʼязкові; відповідь має ще `id` і `version` (SL-261) |
| `GET /board/waitlist` | `offer` має ще `reason`: `unknown_languages` чи `confirm` (автоматичне додавання вимкнене), і `count` — скільки версій у пропозиції (SL-249) |
| `GET /board/waitlist/<id>/versions` | збережені версії пропозиції у формі відповіді `GET /board/searches/<id>` та ще `reason`, `entry` (`id`, `title`, `season`). Пошук не запускає, 24-годинної межі не має. Запису чи пропозиції немає → 404 (SL-249) |
| `POST /board/waitlist/<id>/rows/<n>/check` | «Перевірити довше», як у видачі (SL-249) |

Рядок у збережених версіях має ще `owned`: `true`, коли версію вже додано (SL-249).

## Картка

`GET /board/titles/<id>`:

| Поле | Тип | Задача |
|---|---|---|
| `tmdb_id` | число або `null` | SL-253 |
| `tmdb_exact` | `bool`: `info_url` веде саме на цей тайтл, а не на пошук | SL-253 |
| `waits` | `[{"id", "season", "state", "stage"}]` — записи автопошуку цього тайтла | SL-253 |
| `active_seasons` | номери сезонів з активною версією | SL-253 |
| `releases[].series.reason` | причина, чому нові серії не додаються: `magnet`, `own_torrent`, `no_link`, `total_unknown`, `complete`, `replaced` | є вже |
| `progress` | [прогрес](#прогрес) або `null` | SL-278 |
| `want` | `bool` або `null` | SL-279 |

Усі сезони каталогу екран бере з `GET /board/catalog/seasons?…&group=series`, тому картка не чекає на каталог.

`GET /board/titles/<id>/play` приймає ще необовʼязкові `season` і `episode`: `url` веде на сторінку цієї серії в Jellyfin (SL-278).

`PUT` і `DELETE /board/titles/<id>/want` → 204, повтор нічого не міняє; тайтл без твору → 409, `code: "no_work"` (SL-279).

## Сповіщення

`GET /board/notifications` (SL-235):

| Поле | Тип |
|---|---|
| `poster` | адреса постера або `null` |
| `season` | число або `null` |
| `episodes` | номери нових серій за зростанням, без повторів; `[]` — не про серії |
| `link.season`, `link.release` | сезон і версія, які відкрити; `null` — не задано |

`link.kind` дістає значення `versions`, `link.id` — id запису автопошуку (SL-249). Нові види `kind`: `finished` — автопошук завершено (SL-264), `no_space` — бракує місця для кращої версії (SL-248), `unknown_langs` — 4K з невідомими мовами (SL-249).

## Трекери

`GET /board/trackers` → `{"items": [{"id", "name", "privacy", "enabled", "problem"}]}` (SL-269). `id` — сталий id із Prowlarr; `privacy` — `public`, `semi_private`, `private`; `enabled` — увімкнено у Slate; `problem` — готовий текст або `null`. Prowlarr мовчить → `items: null`.

`POST /board/trackers/<id>/test` → `{"status", "reason"}` (SL-269). `status`: `ok`, `failed`, `timeout`, `gone`, `off`. `reason` — зрозуміле речення без тексту від Prowlarr. Перевірка вже йде → 409, `code: "test_running"`; вона одна за раз на весь сервер, а не на трекер. Prowlarr недосяжний → 503, `code: "prowlarr_unavailable"`. `problem`: вимкнений у Prowlarr чи тимчасово заблокований ним трекер має текст, решта — `null`.

## Імпорт `.torrent`

`GET /torrent-files/<id>` (SL-274): `season` — розпізнаний сезон або `null` для фільму; `season_named` — `false`, коли сезону ніде не названо. `PUT /torrent-files/<id>/work` приймає необовʼязковий `season`; діє лише за `season_named: false`, інакше 422.

## Прогрес

```json
{"season": 3, "episode": 5, "position_s": 1860, "duration_s": 3000, "percent": 62, "at": "2027-01-01T20:31:00Z"}
```

Для фільму `season` і `episode` — `null`. Поле є лише для незавершеного перегляду. Для серіалу — найновіша незавершена серія.

`GET /board/viewers` → `{"items": [{"id", "name"}]}` (SL-275).

## Адреси борди

Кожну додати і в `web/src/routes.tsx`, і в `app/infrastructure/http/board.py`.

| Адреса | Екран | Задача |
|---|---|---|
| `/search` | пошук тайтла | SL-240 |
| `/search/<id>` | версії (є вже) | — |
| `/wait/<id>/versions` | «Потрібне твоє рішення» | SL-252 |
| `/settings/languages`, `/settings/quality`, `/settings/limits`, `/settings/schedule`, `/settings/trackers`, `/settings/services` | розділи налаштувань | SL-265 |
| `/settings/status` | «Стан системи»; `/account` переспрямовує сюди | SL-265 |
| `/settings/accounts` | «Акаунти» | SL-275 |
| `/trackers/connect` | помічник підключення трекера | SL-273 |

## Таблиці

| Таблиця чи колонка | Що зберігає | Задача |
|---|---|---|
| `board_events.details` (JSONB, може бути `NULL`) | `season`, `episodes`, `release` і `poster` події | SL-235 |
| `genres` (`id`, `name` — унікальна без урахування регістру), `work_genres` (`work_id`, `genre_id`, разом ключ) | довідник і звʼязки; `works.genres` лишається до SL-283 | SL-236 |
| `release_files` (`info_hash` — ключ, `file` JSONB, `read_at`) | прочитані доріжки; у `file` — факти й `slowness` | SL-243 |
| `viewers` (`id`, `name`, `created_at`); `played.viewer_id`, `played_versions.viewer_id` | акаунти й чиї це перегляди | SL-275 |
| `playback_positions` (`viewer_id`, `work_id`, `season`, `episode`, `position_s`, `duration_s`, `at`) | незавершені перегляди; унікальні акаунт, твір, сезон і серія, `NULL` рівні між собою | SL-276 |
| `viewer_wants` (`viewer_id`, `work_id`, `added_at`; перші два — ключ) | «Хочу подивитися» | SL-279 |

`wishlist` у чинному коді означає інше — «додано з листа очікування». Для закладки цього слова не вживати.
