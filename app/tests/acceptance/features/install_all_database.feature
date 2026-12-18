# language: uk
Функціонал: База й користувач slate, пароль лише в slate.env

  Передумова:
    Дано сервер Debian 13
    І сервер згенерує пароль бази "Tn9-secret-from-server"

  Сценарій: Створюються користувач і база slate
    Коли виконують slate install
    Тоді від користувача postgres виконано SQL з "CREATE ROLE slate"
    І від користувача postgres виконано команду з "CREATE DATABASE slate OWNER slate"

  Сценарій: Пароль потрапляє лише у slate.env з правами 0600
    Коли виконують slate install
    Тоді у файлі налаштувань є рядок "SLATE_DATABASE_URL=postgresql+psycopg://slate:Tn9-secret-from-server@127.0.0.1:5432/slate"
    І файл налаштувань має права "0600"
    І пароля немає в прогресі, у командах і в інших файлах
    І пароль переданий лише через stdin одного виклику SQL

  Сценарій: Збій SQL не показує пароль і не лишає адресу бази у файлі
    Дано SQL падає з "psql завершилась з кодом 3"
    Коли виконують slate install
    Тоді встановлення зупинено з повідомленням, що містить "PostgreSQL"
    І повідомлення про зупинку містить "psql завершилась з кодом 3"
    І пароля немає в прогресі, у командах і в інших файлах
    І у файлі налаштувань немає рядка "SLATE_DATABASE_URL=postgresql+psycopg://slate:Tn9-secret-from-server@127.0.0.1:5432/slate"

  Сценарій: Наявна адреса бази й пароль не міняються
    Дано встановлено пакети "postgresql"
    І є файл налаштувань з вмістом "SLATE_DATABASE_URL=postgresql+psycopg://slate:old@127.0.0.1:5432/slate"
    Коли виконують slate install
    Тоді прогрес містить "[2/11] PostgreSQL: уже встановлено, пропускаю"
    І у файлі налаштувань є рядок "SLATE_DATABASE_URL=postgresql+psycopg://slate:old@127.0.0.1:5432/slate"
    І SQL не виконувався

  Сценарій: Наявна база slate не створюється вдруге
    Дано база "slate" уже є
    Коли виконують slate install
    Тоді команди CREATE DATABASE не було
    І у файлі налаштувань є рядок "SLATE_DATABASE_URL=postgresql+psycopg://slate:Tn9-secret-from-server@127.0.0.1:5432/slate"
