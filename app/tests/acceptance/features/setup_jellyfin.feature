# language: uk
Функціонал: Майстер slate setup — Jellyfin

  Сценарій: Стартовий майстер проходить через API з логіном і паролем, які ввела людина
    Дано теки й адреса сервера вже налаштовані
    І Jellyfin ще не налаштований
    І на питання "JELLYFIN_ADMIN_USER" відповідь "olena"
    І на питання "JELLYFIN_ADMIN_PASSWORD" відповідь "s3cret-pass"
    І на питання "JELLYFIN_LANGUAGE" відповідь "uk"
    Коли запускають крок "jellyfin"
    Тоді Jellyfin пройшов стартовий майстер з мовою "uk" і адміном "olena"
    І Jellyfin отримав пароль адміна "s3cret-pass" лише в запиті створення адміна
    І у виводі майстра немає "s3cret-pass"

  Сценарій: Створюються бібліотеки фільмів, серіалів, скачаного й .strm на теках кроку folders
    Дано теки й адреса сервера вже налаштовані
    І Jellyfin ще не налаштований
    І на питання "JELLYFIN_ADMIN_USER" відповідь "olena"
    І на питання "JELLYFIN_ADMIN_PASSWORD" відповідь "s3cret-pass"
    Коли запускають крок "jellyfin"
    Тоді у Jellyfin є бібліотека "Фільми" типу "movies" на теці "media/movies"
    І у Jellyfin є бібліотека "Серіали" типу "tvshows" на теці "media/shows"
    І у Jellyfin є бібліотека "Фільми (.strm)" типу "movies" на теці "strm/movies"
    І у Jellyfin є бібліотека "Серіали (.strm)" типу "tvshows" на теці "strm/shows"
    І у Jellyfin є бібліотека "Фільми (скачані)" типу "movies" на теці "downloads/movies"
    І у Jellyfin є бібліотека "Серіали (скачані)" типу "tvshows" на теці "downloads/shows"

  Сценарій: Ключ API для slate пишеться в налаштування, а не у вивід
    Дано теки й адреса сервера вже налаштовані
    І Jellyfin ще не налаштований
    І на питання "JELLYFIN_ADMIN_USER" відповідь "olena"
    І на питання "JELLYFIN_ADMIN_PASSWORD" відповідь "s3cret-pass"
    Коли запускають крок "jellyfin"
    Тоді у Jellyfin є ключ API застосунку "slate"
    І у файлі налаштувань "SLATE_JELLYFIN_API_KEY" дорівнює ключу API застосунку "slate"
    І у файлі налаштувань "SLATE_JELLYFIN_URL" дорівнює "http://127.0.0.1:8096"
    І у виводі майстра немає ключа API застосунку "slate"
    І у виводі майстра немає "s3cret-pass"

  Сценарій: Jellyfin уже налаштований — питається логін адміна й додається лише відсутнє
    Дано теки й адреса сервера вже налаштовані
    І Jellyfin уже налаштований: адмін "olena" з паролем "s3cret-pass"
    І у Jellyfin є бібліотека "Фільми" на теці "media/movies"
    І у Jellyfin є ключ API застосунку "slate" зі значенням "existing-key"
    І на питання "JELLYFIN_ADMIN_USER" відповідь "olena"
    І на питання "JELLYFIN_ADMIN_PASSWORD" відповідь "s3cret-pass"
    Коли запускають крок "jellyfin"
    Тоді стартовий майстер Jellyfin не запускався
    І у Jellyfin рівно 1 бібліотека "Фільми"
    І у Jellyfin є бібліотека "Серіали" типу "tvshows" на теці "media/shows"
    І у Jellyfin є бібліотека "Фільми (.strm)" типу "movies" на теці "strm/movies"
    І у Jellyfin є бібліотека "Серіали (.strm)" типу "tvshows" на теці "strm/shows"
    І у Jellyfin є бібліотека "Фільми (скачані)" типу "movies" на теці "downloads/movies"
    І у Jellyfin є бібліотека "Серіали (скачані)" типу "tvshows" на теці "downloads/shows"
    І у Jellyfin лише один ключ API
    І у файлі налаштувань "SLATE_JELLYFIN_API_KEY" дорівнює "existing-key"

  Сценарій: Повторний крок нічого не дублює
    Дано теки й адреса сервера вже налаштовані
    І Jellyfin уже налаштований: адмін "olena" з паролем "s3cret-pass"
    І на питання "JELLYFIN_ADMIN_USER" відповідь "olena"
    І на питання "JELLYFIN_ADMIN_PASSWORD" відповідь "s3cret-pass"
    Коли запускають крок "jellyfin"
    І запускають крок "jellyfin"
    Тоді у Jellyfin рівно 1 бібліотека "Фільми (скачані)"
    І у Jellyfin рівно 1 бібліотека "Серіали (скачані)"
    І у Jellyfin створено рівно 6 бібліотек

  Сценарій: Хибний пароль адміна — питання повторюється
    Дано теки й адреса сервера вже налаштовані
    І Jellyfin уже налаштований: адмін "olena" з паролем "s3cret-pass"
    І на питання "JELLYFIN_ADMIN_USER" відповідь "olena"
    І на питання "JELLYFIN_ADMIN_PASSWORD" відповіді "wrong-pass", "s3cret-pass"
    Коли запускають крок "jellyfin"
    Тоді у виводі майстра є "Логін або пароль не підійшли"
    І у Jellyfin є ключ API застосунку "slate"
    І у виводі майстра немає "wrong-pass"

  Сценарій: Jellyfin недоступний — майстер зупиняється з порадою
    Дано теки й адреса сервера вже налаштовані
    І Jellyfin недоступний
    Коли запускають крок "jellyfin"
    Тоді майстер зупинився з поясненням, що Jellyfin недоступний
    І у файлі налаштувань немає "SLATE_JELLYFIN_API_KEY"

  Сценарій: Наприкінці — підказка, як підключити ТВ-клієнт Jellyfin
    Дано теки й адреса сервера вже налаштовані
    І Jellyfin ще не налаштований
    І на питання "JELLYFIN_ADMIN_USER" відповідь "olena"
    І на питання "JELLYFIN_ADMIN_PASSWORD" відповідь "s3cret-pass"
    Коли запускають крок "jellyfin"
    Тоді у виводі майстра є "http://192.168.1.20:8096"
    І у виводі майстра є "ТВ"
