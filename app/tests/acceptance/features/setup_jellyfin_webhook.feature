# language: uk
Функціонал: Майстер slate setup — вебхук Jellyfin

  Сценарій: Плагіна Webhook нема — він ставиться через API Jellyfin і Jellyfin перезапускається
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    Коли запускають крок "webhook"
    Тоді Jellyfin отримав запит на встановлення плагіна "Webhook" з каталогу
    І Jellyfin перезапускався 1 раз
    І плагін "Webhook" у Jellyfin активний

  Сценарій: Плагін уже стоїть — він не ставиться й Jellyfin не перезапускається
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І у Jellyfin уже стоїть плагін "Webhook"
    Коли запускають крок "webhook"
    Тоді Jellyfin не отримував запитів на встановлення плагінів
    І Jellyfin перезапускався 0 раз
    І плагін надсилає вебхук "slate"

  Сценарій: Плагін шле подію «переглянуто» на адресу slate на цьому сервері
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    Коли запускають крок "webhook"
    Тоді вебхук "slate" плагіна веде на "http://127.0.0.1:8000/jellyfin/webhook"
    І вебхук "slate" слухає лише подію "PlaybackStop"
    І вебхук "slate" охоплює фільми й серії

  Сценарій: Адреса береться з порту API із налаштувань
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І у налаштуваннях slate задано "SLATE_API_PORT=8100"
    Коли запускають крок "webhook"
    Тоді вебхук "slate" плагіна веде на "http://127.0.0.1:8100/jellyfin/webhook"

  Сценарій: Шаблон тіла віддає поля, які читає slate
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    Коли запускають крок "webhook"
    Тоді шаблон вебхука "slate" містить поля "NotificationType, ItemType, Name, Year, SeriesName, SeasonNumber, EpisodeNumber, PlayedToCompletion, UtcTimestamp"

  Сценарій: Секрет генерується, пишеться в налаштування slate і в заголовок плагіна, але не у вивід
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І майстер генерує секрет "generated-secret-0001"
    Коли запускають крок "webhook"
    Тоді у файлі налаштувань "SLATE_JELLYFIN_WEBHOOK_SECRET" дорівнює "generated-secret-0001"
    І вебхук "slate" надсилає заголовок "Authorization" зі значенням "Bearer generated-secret-0001"
    І у виводі майстра немає "generated-secret-0001"

  Сценарій: Повторний запуск і «лишити як є» нічого не чіпає
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І майстер генерує секрет "generated-secret-0001"
    І крок "webhook" уже пройдено
    Коли запускають крок "webhook" ще раз
    Тоді Jellyfin записував налаштування плагіна 1 раз
    І Jellyfin перезапускався 1 раз
    І у файлі налаштувань "SLATE_JELLYFIN_WEBHOOK_SECRET" дорівнює "generated-secret-0001"

  Сценарій: Повторний запуск без «лишити» не дублює вебхук і не міняє секрет
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І майстер генерує секрети "generated-secret-0001", "generated-secret-0002"
    І крок "webhook" уже пройдено
    І на питання "keep:webhook" відповідь "ні"
    Коли запускають крок "webhook" ще раз
    Тоді у плагіні рівно 1 вебхук "slate"
    І Jellyfin записував налаштування плагіна 1 раз
    І Jellyfin перезапускався 1 раз
    І у файлі налаштувань "SLATE_JELLYFIN_WEBHOOK_SECRET" дорівнює "generated-secret-0001"
    І вебхук "slate" надсилає заголовок "Authorization" зі значенням "Bearer generated-secret-0001"

  Сценарій: Людина стерла вебхук у плагіні — він повертається з тим самим секретом
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І майстер генерує секрети "generated-secret-0001", "generated-secret-0002"
    І крок "webhook" уже пройдено
    І у плагіні стерто всі вебхуки
    І на питання "keep:webhook" відповідь "ні"
    Коли запускають крок "webhook" ще раз
    Тоді у плагіні рівно 1 вебхук "slate"
    І вебхук "slate" надсилає заголовок "Authorization" зі значенням "Bearer generated-secret-0001"

  Сценарій: Секрет у плагіні розійшовся з налаштуваннями — плагін виправляється, секрет лишається
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І майстер генерує секрети "generated-secret-0001", "generated-secret-0002"
    І крок "webhook" уже пройдено
    І у плагіні вебхук "slate" має чужий заголовок "Authorization" зі значенням "Bearer old-secret"
    І на питання "keep:webhook" відповідь "ні"
    Коли запускають крок "webhook" ще раз
    Тоді у плагіні рівно 1 вебхук "slate"
    І вебхук "slate" надсилає заголовок "Authorization" зі значенням "Bearer generated-secret-0001"

  Сценарій: Чужі вебхуки плагіна лишаються
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І у Jellyfin уже стоїть плагін "Webhook"
    І у плагіні є чужий вебхук "telegram-alerts"
    Коли запускають крок "webhook"
    Тоді у плагіні рівно 1 вебхук "slate"
    І у плагіні є чужий вебхук "telegram-alerts"

  Сценарій: Надто короткий секрет у налаштуваннях замінюється новим
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І у налаштуваннях slate задано "SLATE_JELLYFIN_WEBHOOK_SECRET=short"
    І майстер генерує секрет "generated-secret-0001"
    І на питання "keep:webhook" відповідь "ні"
    Коли запускають крок "webhook"
    Тоді у файлі налаштувань "SLATE_JELLYFIN_WEBHOOK_SECRET" дорівнює "generated-secret-0001"

  Сценарій: Jellyfin недоступний — зрозуміле повідомлення й повтор
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І Jellyfin не відповідає на перший запит
    І на питання "retry:webhook" відповідь повтор один раз
    Коли запускають крок "webhook"
    Тоді у виводі майстра є "Jellyfin не відповідає"
    І плагін надсилає вебхук "slate"
    І у плагіні рівно 1 вебхук "slate"

  Сценарій: Відмова від повтору — крок зупиняється, секрет у налаштування не потрапляє
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І Jellyfin не відповідає на перші 100 запитів
    І на питання "retry:webhook" відповідь "ні"
    Коли запускають крок "webhook"
    Тоді майстер зупинився з поясненням, що Jellyfin не відповідає
    І у файлі налаштувань немає "SLATE_JELLYFIN_WEBHOOK_SECRET"

  Сценарій: Jellyfin не знає плагіна в каталозі — пояснення без повтору
    Дано Jellyfin налаштований для slate з ключем API "jf-key"
    І в каталозі Jellyfin нема плагіна "Webhook"
    Коли запускають крок "webhook"
    Тоді майстер зупинився з поясненням, що плагін Webhook не вдалося поставити
    І у файлі налаштувань немає "SLATE_JELLYFIN_WEBHOOK_SECRET"

  Сценарій: Ще нема ключа API Jellyfin — порада пройти крок jellyfin
    Дано у налаштуваннях slate ще нема ключа API Jellyfin
    Коли запускають крок "webhook"
    Тоді майстер зупинився з порадою спершу пройти крок "jellyfin"
