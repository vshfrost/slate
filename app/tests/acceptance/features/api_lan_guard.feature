# language: uk
Функціонал: API slate у домашній мережі: перевірка Host і Origin
  API відкрите без входу для пристроїв домашньої мережі, але сторонній сайт у браузері людини ним керувати не може.

  Передумова:
    Дано API slate на сервері "slate-box" з адресою "192.168.1.20"

  Сценарій: Запит за LAN-адресою працює
    Коли надсилають GET "/healthz" із Host "192.168.1.20:8000"
    Тоді відповідь 200
    І чужий Host "evil.example" відхиляється

  Сценарій: Запит за localhost працює
    Коли надсилають GET "/healthz" із Host "localhost:8000"
    Тоді відповідь 200
    І чужий Host "evil.example" відхиляється

  Сценарій: Запит за 127.0.0.1 працює
    Коли надсилають GET "/healthz" із Host "127.0.0.1"
    Тоді відповідь 200
    І чужий Host "evil.example" відхиляється

  Сценарій: Запит за ім'ям сервера працює
    Коли надсилають GET "/healthz" із Host "slate-box"
    Тоді відповідь 200
    І чужий Host "evil.example" відхиляється

  Сценарій: Запит за ім'ям сервера в зоні .local працює
    Коли надсилають GET "/healthz" із Host "slate-box.local:8000"
    Тоді відповідь 200
    І чужий Host "evil.example" відхиляється

  Сценарій: Регістр у Host не має значення
    Коли надсилають GET "/healthz" із Host "SLATE-BOX"
    Тоді відповідь 200
    І чужий Host "evil.example" відхиляється

  Сценарій: Чужий Host — відмова
    Коли надсилають GET "/healthz" із Host "evil.example"
    Тоді відповідь 403 з кодом "host_not_allowed"

  Сценарій: Чужий Host із портом — відмова
    Коли надсилають GET "/healthz" із Host "evil.example:8000"
    Тоді відповідь 403 з кодом "host_not_allowed"

  Сценарій: Чужа IP-адреса в Host — відмова
    Коли надсилають GET "/healthz" із Host "192.168.1.99"
    Тоді відповідь 403 з кодом "host_not_allowed"

  Сценарій: Ім'я з чужим закінченням — відмова
    Коли надсилають GET "/healthz" із Host "slate-box.evil.example"
    Тоді відповідь 403 з кодом "host_not_allowed"

  Сценарій: Додане в налаштуваннях ім'я працює
    Дано в налаштуваннях дозволено ім'я "home.lan"
    Коли надсилають GET "/healthz" із Host "home.lan"
    Тоді відповідь 200
    І чужий Host "evil.example" відхиляється

  Сценарій: Хост адреси зворотного виклику чату працює
    Дано чат через notificator із зворотною адресою "http://app:8000/chat/action"
    Коли надсилають GET "/healthz" із Host "app:8000"
    Тоді відповідь 200
    І чужий Host "evil.example" відхиляється

  Сценарій: Зміна чогось із чужим Origin — відмова
    Коли надсилають POST "/jellyfin/webhook" із Origin "https://evil.example"
    Тоді відповідь 403 з кодом "origin_not_allowed"

  Сценарій: Origin null — відмова
    Коли надсилають POST "/jellyfin/webhook" із Origin "null"
    Тоді відповідь 403 з кодом "origin_not_allowed"

  Сценарій: Чужий Origin на PUT і DELETE — теж відмова
    Коли надсилають PUT "/anything" із Origin "https://evil.example"
    Тоді відповідь 403 з кодом "origin_not_allowed"
    Коли надсилають DELETE "/anything" із Origin "https://evil.example"
    Тоді відповідь 403 з кодом "origin_not_allowed"

  Сценарій: Origin із LAN-адреси сервера проходить, далі потрібен токен
    Коли надсилають POST "/jellyfin/webhook" із Origin "http://192.168.1.20:8000"
    Тоді відповідь 401
    І чужий Origin "https://evil.example" на POST відхиляється

  Сценарій: Без Origin (не браузер) запит проходить, далі потрібен токен
    Коли надсилають POST "/jellyfin/webhook" без Origin
    Тоді відповідь 401
    І чужий Origin "https://evil.example" на POST відхиляється

  Сценарій: Читання із чужим Origin нічого не міняє, тож дозволене
    Коли надсилають GET "/healthz" із Origin "https://evil.example"
    Тоді відповідь 200
    І чужий Origin "https://evil.example" на POST відхиляється

  Сценарій: Чужий Host і чужий Origin разом — відмова за Host
    Коли надсилають POST "/jellyfin/webhook" із Host "evil.example" і Origin "https://evil.example"
    Тоді відповідь 403 з кодом "host_not_allowed"

  Сценарій: /healthz відкритий без токена
    Коли надсилають GET "/healthz" із Host "192.168.1.20"
    Тоді відповідь 200
    І чужий Host "evil.example" відхиляється

  Сценарій: /jellyfin/webhook без токена — 401
    Коли надсилають POST "/jellyfin/webhook" без Origin
    Тоді відповідь 401
    І чужий Origin "https://evil.example" на POST відхиляється

  Сценарій: /chat/inbound без токена — 401
    Коли надсилають POST "/chat/inbound" без Origin
    Тоді відповідь 401
    І чужий Origin "https://evil.example" на POST відхиляється

  Сценарій: /chat/action без токена — 401
    Коли надсилають POST "/chat/action" без Origin
    Тоді відповідь 401
    І чужий Origin "https://evil.example" на POST відхиляється

  Сценарій: Помилки мають один формат: невідомий шлях
    Коли надсилають GET "/nema-takoho" із Host "192.168.1.20"
    Тоді відповідь 404 у єдиному форматі помилок
    І у відповіді нема "/nema-takoho"

  Сценарій: Помилки мають один формат: хибний метод
    Коли надсилають POST "/healthz" без Origin
    Тоді відповідь 405 у єдиному форматі помилок

  Сценарій: Помилки мають один формат: відмова за Host
    Коли надсилають GET "/healthz" із Host "evil.example"
    Тоді відповідь 403 у єдиному форматі помилок

  Сценарій: Помилки мають один формат: відмова за Origin
    Коли надсилають POST "/jellyfin/webhook" із Origin "https://evil.example"
    Тоді відповідь 403 у єдиному форматі помилок

  Сценарій: Відмова не містить налаштувань сервера
    Коли надсилають GET "/healthz" із Host "evil.example"
    Тоді у відповіді нема "192.168.1.20"
    І у відповіді нема "slate-box"
    І відповідь 403 з кодом "host_not_allowed"
    І чужий Origin "https://evil.example" на POST відхиляється
