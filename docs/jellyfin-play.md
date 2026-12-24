# Відтворення в Jellyfin: посилання з борди й перекодування

Перевірено 2026-12-22 на справжньому Jellyfin 12.4.0 (образ `jellyfin/jellyfin:latest`) і Chromium 161 (Playwright).
Файли — синтетичні кліпи 3–4 с, зроблені `ffmpeg`; `.strm` вели на звичайний HTTP-сервер із Range. Сервер — 2 ядра CPU без GPU.
Висновки цього документа використовує кнопка «Відтворити» на картці тайтла (SL-107, [web.md](web.md#інформація-і-відтворити)): профіль браузера — `infrastructure/media/jellyfin_browser_profile.py`, запити — `infrastructure/media/jellyfin_playback.py`.

## Підсумок

- Посилання на тайтл: `<адреса Jellyfin>/web/#/details?id=<id>`. Воно відкриває **сторінку тайтла**, а не відтворення:
  жодна перевірена прикмета (`autoplay`, `play`, `startPlayback`), як і `#/video?id=`, відтворення не запускає. Людина натискає «Play».
- Id — це поле `Id` предмета Jellyfin; шукати його треба за **шляхом файлу** (`Path`), а не за назвою й роком.
- Чи перекодовуватиме браузер, краще питати в Jellyfin: `POST /Items/{id}/PlaybackInfo` із профілем браузера **і** `AudioStreamIndex`.
- Без входу в Jellyfin людина бачить форму входу, а після входу потрапляє на ту саму сторінку тайтла.

## Посилання на тайтл

| Що | Посилання | Перевірено |
|---|---|---|
| Фільм, серія, серіал | `http://<хост>:8096/web/#/details?id=<id без дефісів чи з ними>` | відкриває сторінку з кнопкою «Play» |
| Старий вигляд | `/web/index.html#!/details?id=<id>` | теж працює (переписується на `#/details`) |
| З `&serverId=…` | необов'язково | з ним і без нього те саме |

- Відтворення з посилання **не починається**: `autoplay=true`, `play=true`, `startPlayback=true`, `autoplay=1` — сторінка тайтла, елемента `<video>` нема.
  `#/video?id=<id>` без запущеного відтворення переписується на головну.
- Одне натискання «Play» запускає відтворення: фільм і серія — одразу; сторінка серіалу — «наступна серія» (`Next Up`) чи перша.
  Після кінця кліпу клієнт сам повертає на сторінку тайтла.
- Хибний id — порожня сторінка без «Play» і без помилки.
- Хост у посиланні має збігатися з тим, на якому людина входила: у `localhost` замість `127.0.0.1` довелося входити знову
  (вхід зберігається за адресою сайту). Тож у посиланні має стояти LAN-адреса Jellyfin, за якою людина входить, а не `127.0.0.1` чи ім'я docker-сервісу
  (`SLATE_JELLYFIN_URL` для цього не годиться: це адреса для процесу worker).
- Для `.strm` браузер бере відео **прямо за адресою з файлу** (запити Range до `SLATE_STREAM_BASE_URL`), тож ця адреса має бути
  досяжна з пристрою людини, а не лише з сервера.
- Посилання без `api_key` у URL: ключ у посиланні був би секретом у чаті. Посилання з `…/Videos/<id>/stream?api_key=…` не використовувати.

## Id тайтла в Jellyfin

Вхід: ключ API (`SLATE_JELLYFIN_API_KEY`) у заголовку `Authorization: MediaBrowser Token="<ключ>"`.
Список предметів з ключем працює без `UserId`; `GET /Items/{id}` і `PlaybackInfo` — лише з `UserId` у запиті (інакше 400).

```
GET /Items?Recursive=true&IncludeItemTypes=Movie,Episode&Fields=Path&StartIndex=0&Limit=500&EnableTotalRecordCount=false
```

У відповіді в кожного предмета є `Id` і `Path` (шлях **усередині контейнера Jellyfin**, напр. `/strm/movies/Назва (Рік)/Назва (Рік).strm`).
Шукати треба збіг **хвоста шляху**: `movies/<Назва (Рік)>/<файл>`, бо корінь у slate (`SLATE_STRM_DIR`) і в Jellyfin різний.

| Що відкриваємо | Звідки Path | Який Id брати |
|---|---|---|
| Фільм зі `.strm` | `movies/<Назва (Рік)>/<Назва (Рік)>.strm` ([stream.md](stream.md)) | `Id` предмета типу `Movie` |
| Скачаний фільм | шлях відеофайлу в теці завантажень, яку Jellyfin бачить | `Id` предмета типу `Movie` |
| Серія (`.strm` чи скачана) | шлях файлу серії | `Id` предмета типу `Episode` |
| Серіал | будь-яка серія | `SeriesId` цієї серії → сторінка серіалу |

Що виміряно:

- Фільтри `path=…` і `anyProviderIdEquals=…` у запиті Jellyfin 12.4 **ігнорує**: повертається все. Список треба фільтрувати самим за `Path`.
- Назва й рік у Jellyfin **не збігаються з назвою теки**, коли він знайшов твір в інтернеті: `Real DTS (2018).mkv` став «Real», 2017;
  `Real Film (2020).mkv` — «Sometimes It Felt So Real…». `.strm`, який нічим не знайшовся, лишає назву теки. Тож пошук за назвою (`searchTerm`) ненадійний.
- Серії: `Episode` має `SeriesId`, `SeasonId`, `ParentIndexNumber` (сезон), `IndexNumber` (серія).
  Серії одного сезону: `GET /Shows/<SeriesId>/Episodes?season=<N>&Fields=Path`.
- Новий `.strm` з'являється в списку лише **після скану бібліотеки**: до `POST /Library/Refresh` предмета нема, після — за ~0,6 с (маленька бібліотека).
  Тож id шукати після оновлення бібліотеки в задачі `stream`, з кількома повторами, а не одразу.

## Чи потрібне перекодування

Два способи.

| | Відповідь Jellyfin (`PlaybackInfo` із профілем) | Перевірка в самому браузері |
|---|---|---|
| Що знає | усе, що вирішує сервер: кодек, профіль, рівень, HDR/DV, контейнер, бітрейт, число каналів | лише чи вміє браузер кодек: `canPlayType`, `MediaSource.isTypeSupported` |
| Кодеки треба знати наперед | ні, сервер бере їх із файлу | так, а їх однаково дає Jellyfin (`MediaStreams`) чи `ffprobe` |
| TrueHD, DTS | відповідає (перекодування звуку) | не спитаєш: у `canPlayType` для них `no`, але це не доводить, що Jellyfin перекодує |
| Збігається з тим, що зробить клієнт | так: веб-клієнт діє за тією самою відповіддю | ні, лише наближення |
| Зайвий код на борді | один запит + профіль | перелік кодеків, їх рядки, розбір рівнів |

**Вибрано: `PlaybackInfo` з профілем браузера.** Браузерна перевірка не дає нічого, чого нема у відповіді Jellyfin, а кодеки однаково треба брати в нього.

### Запит

```
POST /Items/{id}/PlaybackInfo?UserId=<id користувача tv>
Authorization: MediaBrowser Token="<ключ>"

{ "DeviceProfile": <профіль браузера>, "IsPlayback": false, "AutoOpenLiveStream": false,
  "MaxStreamingBitrate": 2147483647, "AudioStreamIndex": <DefaultAudioStreamIndex> }
```

- **`AudioStreamIndex` обов'язковий.** Без нього Jellyfin для H.264 з TrueHD чи DTS відповів `SupportsDirectPlay: true`
  (веб-клієнт тоді все одно перекодував звук). Порядок: перший запит без індексу → `MediaSources[0].DefaultAudioStreamIndex` → другий із ним; так робить й веб-клієнт.
- Профіль `DeviceProfile` — той, що веб-клієнт Jellyfin шле з Chromium; його можна зберегти як постійний JSON в slate
  (знято з реального запиту; Chromium 161 без HEVC і AC-3). Свій профіль для Safari чи Chrome з апаратним HEVC відрізнятиметься:
  сервер вирішує за профілем, тож відповідь чесна лише для того браузера, чий профіль надіслано. Це обмеження вибраного способу.
- Рішення: `SupportsDirectPlay` (чи `SupportsDirectStream`) — `true` → без перекодування. Обидва `false` і є `TranscodingUrl`
  → перекодування; **причини — у параметрі `TranscodeReasons=` цього URL** (поле `TranscodeReasons` самого `MediaSource` порожнє).
- Причина лише `AudioCodecNotSupported` — потрібне перекодування тільки звуку (відео підходить); `VideoCodecNotSupported` у причинах —
  перекодовується відео, а це важко (4K на сервері без GPU — понад 10 с до першого кадру). Копіювання відео в першому випадку не перевірялося.
- Без `DeviceProfile` Jellyfin відповів `DirectPlay: true` для всіх файлів — це не відповідь про браузер.
- `IsPlayback: false` — запит нічого не запускає: ffmpeg стартує лише коли клієнт піде за `TranscodingUrl`.
- Без входу (`401`) відповіді нема; публічно доступний лише `GET /System/Info/Public`.

## Перевірені файли

Профіль: Chromium 161 (H.264, VP9, AV1, AAC; без HEVC, AC-3, E-AC-3, TrueHD, DTS). `PlaybackInfo` із `AudioStreamIndex`.
Для `.strm` і скачаного файлу відповіді однакові.

| Файл | Відео / звук | Відповідь Jellyfin | `TranscodeReasons` | Що вийшло в браузері |
|---|---|---|---|---|
| 1080p H.264 SDR | h264 / aac | DirectPlay, DirectStream | — | `.strm`: відео йде напряму з адреси файлу (Range 206), відео грає за < 3 с |
| 4K HEVC HDR10 | hevc 10 біт / ac3 | перекодування | `VideoCodecNotSupported, AudioCodecNotSupported` | `PlayMethod: Transcode`, перший кадр понад 10 с (4K, 2 CPU, без GPU) |
| 4K Dolby Vision (P8.1, `DOVIWithHDR10`) | hevc / eac3 | перекодування | `VideoCodecNotSupported, AudioCodecNotSupported` | те саме, перший кадр понад 10 с |
| 1080p H.264 + TrueHD | h264 / truehd | перекодування | `AudioCodecNotSupported` | `Transcode`: звук → AAC (чи копіюється відео — не перевірено) |
| 1080p H.264 + DTS | h264 / dts | перекодування | `AudioCodecNotSupported` | як TrueHD |

- Dolby Vision-файл **синтетичний**: HEVC 10 біт з HDR10-метаданими, у sample entry якого дописано блок `dvcC` (профіль 8, рівень 10, сумісність 1).
  Jellyfin його читає як `VideoRangeType: DOVIWithHDR10`; справжнього шару RPU нема, тож поведінку реального Profile 5/8-файла
  це не доводить. Для профілю 5 (без запасного HDR10) відповідь має бути ще суворішою — **не перевірено**.
- Браузер з апаратним HEVC **не перевірявся** (тут такого нема). Спроба «дописати `hevc` у профіль» усе одно дала `VideoCodecNotSupported`,
  тож висновку про Chrome з HEVC цей документ не робить. Dolby Vision у кодек-профілі Chromium не значиться: у тій спробі для DV-файла додалася причина `VideoRangeTypeNotSupported`.
- Звук TrueHD/DTS браузер не відтворює ніколи; для H.264-файлів це дешеве перекодування звуку, для 4K HEVC — додається до важкого відео.

## Що бачить людина без входу в Jellyfin

- Посилання на `/web/#/details?id=<id>` веде на форму входу: «Please sign in», поля User і Password, «Remember Me», «Sign In», «Use Quick Connect», «Forgot Password».
  Адреса стає `…#/login?serverid=…&url=%2Fdetails%3Fid%3D<id>`, тож **після входу відкривається сторінка того ж тайтла**.
- API без входу: `GET /Items/{id}` і `PlaybackInfo` → `401`. Назву тайтла й інші дані без входу не видно.
- У Jellyfin має бути користувач; slate створює `tv` ([setup.md](setup.md)). Людина з бордом входить своїм обліковим записом
  Jellyfin; пароль slate їй не дає.
