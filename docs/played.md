# Вебхук Jellyfin → історія переглянутого

Плагін Webhook Jellyfin (`jellyfin-plugin-webhook`) шле `POST /jellyfin/webhook`; коли фільм чи серію додивились до
кінця, slate пише рядок у таблицю `played`. Акаунт Jellyfin один на всіх, тож «хто» нема. Таблиця `views` (журнал
«поставили стрім/скачування») окрема й не змінюється.

## Що пишеться

| Подія | Результат |
|---|---|
| `PlaybackStop`, `PlayedToCompletion=true`, `ItemType=Movie` | запис: назва, рік, час перегляду; той самий фільм знову пізніше — новий запис |
| те саме, `ItemType=Episode` | один запис на серіал і сезон: номер останньої серії й час оновлюються |
| не до кінця, `ItemAdded`, `PlaybackStart`, музика тощо | `204`, нічого не пишеться |
| додивлена серія без `SeriesName`, `SeasonNumber`, `EpisodeNumber`, фільм без `Name`, подія без `UtcTimestamp` | `422`, нічого не пишеться |

Повтор тієї самої події нічого не міняє: фільм впізнається за назвою, роком і часом, сезон — за серіалом і номером.
Подія старіша за вже записану (запізніла чи давніша серія) запис не відкочує. Час запису — `UtcTimestamp` з події, не
час її приходу.

## Налаштування

| Змінна | Що |
|---|---|
| `SLATE_JELLYFIN_WEBHOOK_SECRET` | секрет вебхука, від 16 символів; порожній — вхід не підіймається (`404`) |

Секрет іде заголовком `Authorization: Bearer <секрет>`; немає чи хибний — `401`, і перевіряється він раніше за тіло.
Не в адресі: адреси потрапляють у логи. Публічний порт не потрібен — Jellyfin і slate на одному сервері. Плагін і секрет налаштовує `slate setup webhook` ([setup.md](setup.md)).

## Тіло запиту

Шаблон плагіна має віддати ці поля (решту slate ігнорує). Числа й булеве можуть бути рядками: у шаблонах їх беруть
у лапки.

```json
{
  "NotificationType": "{{NotificationType}}",
  "ItemType": "{{ItemType}}",
  "Name": "{{{Name}}}",
  "Year": "{{Year}}",
  "SeriesName": "{{{SeriesName}}}",
  "SeasonNumber": "{{SeasonNumber}}",
  "EpisodeNumber": "{{EpisodeNumber}}",
  "PlayedToCompletion": "{{PlayedToCompletion}}",
  "UtcTimestamp": "{{UtcTimestamp}}"
}
```

## Обмеження, які легко порушити

- Таблицю читає `/watched` ([watched.md](watched.md)); нотатки лежать у `played.note`.
- Історію самого Jellyfin до підключення вебхука slate не імпортує.
