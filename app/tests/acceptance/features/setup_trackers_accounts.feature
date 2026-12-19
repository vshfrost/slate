# language: uk
Функціонал: Майстер slate setup — трекери з акаунтом (Toloka й UATorrent)

  Передумова:
    Дано config.xml Prowlarr із ключем "prowlarr-key-0001"
    І Prowlarr приймає ключ "prowlarr-key-0001"
    І Prowlarr знає індексатори "NoNaMe Club, Knaben, YTS, Nyaa.si, SubsPlease"
    І Prowlarr знає індексатори з акаунтом "Toloka.to, UATorrent"
    І акаунт "Toloka.to" має логін "olena" і пароль "tol-secret-77"
    І акаунт "UATorrent" має логін "taras" і пароль "uat-secret-88"
    І на питання "prowlarr:indexers" порожня відповідь

  Сценарій: Акаунти трекерів — текст питання дослівно
    Дано на питання "prowlarr:account" порожня відповідь
    Коли запускають крок "prowlarr"
    Тоді у виводі майстра підряд такі рядки:
      """
      Українська озвучка: маєш акаунт Toloka чи UATorrent?
      Введи логін і пароль або натисни Enter, щоб пропустити.
      """

  Сценарій: Акаунти трекерів — Enter пропускає крок, трекерів з акаунтом нема
    Дано на питання "prowlarr:account" порожня відповідь
    Коли запускають крок "prowlarr"
    Тоді у Prowlarr рівно індексатори "NoNaMe Club, Knaben, YTS"
    І майстер не питав "prowlarr:account:user"

  Сценарій: Акаунти трекерів — правильні логін і пароль додають Toloka
    Дано людина на питання "prowlarr:account" відповідає по черзі: "toloka", ""
    І на питання "prowlarr:account:user" відповідь "olena"
    І на питання "prowlarr:account:password" відповідь "tol-secret-77"
    Коли запускають крок "prowlarr"
    Тоді у виводі майстра є "Toloka.to: додано."
    І у Prowlarr є індексатор "Toloka.to" з логіном "olena" і паролем "tol-secret-77"
    І індексатор "Toloka.to" має тег "flaresolverr"

  Сценарій: Акаунти трекерів — неправильні дані, повідомлення й друга спроба
    Дано людина на питання "prowlarr:account" відповідає по черзі: "uatorrent", ""
    І людина на питання "prowlarr:account:user" відповідає по черзі: "taras", "taras"
    І людина на питання "prowlarr:account:password" відповідає по черзі: "wrong-pass-1", "uat-secret-88"
    Коли запускають крок "prowlarr"
    Тоді у виводі майстра є "UATorrent: Prowlarr не прийняв логін і пароль."
    І у Prowlarr є індексатор "UATorrent" з логіном "taras" і паролем "uat-secret-88"

  Сценарій: Акаунти трекерів — після неправильних даних можна пропустити
    Дано людина на питання "prowlarr:account" відповідає по черзі: "toloka", ""
    І людина на питання "prowlarr:account:user" відповідає по черзі: "olena", ""
    І на питання "prowlarr:account:password" відповідь "wrong-pass-1"
    Коли запускають крок "prowlarr"
    Тоді майстер завершився без помилки
    І у виводі майстра є "Toloka.to: Prowlarr не прийняв логін і пароль."
    І у Prowlarr рівно індексатори "NoNaMe Club, Knaben, YTS"

  Сценарій: Акаунти трекерів — можна додати обидва
    Дано людина на питання "prowlarr:account" відповідає по черзі: "1", "2", ""
    І людина на питання "prowlarr:account:user" відповідає по черзі: "olena", "taras"
    І людина на питання "prowlarr:account:password" відповідає по черзі: "tol-secret-77", "uat-secret-88"
    Коли запускають крок "prowlarr"
    Тоді у Prowlarr рівно індексатори "NoNaMe Club, Knaben, YTS, Toloka.to, UATorrent"

  Сценарій: Акаунти трекерів — пароль вводиться приховано й ніде не лишається
    Дано людина на питання "prowlarr:account" відповідає по черзі: "toloka", "uatorrent", ""
    І людина на питання "prowlarr:account:user" відповідає по черзі: "olena", "taras", ""
    І людина на питання "prowlarr:account:password" відповідає по черзі: "tol-secret-77", "wrong-pass-2"
    Коли запускають крок "prowlarr"
    Тоді пароль питали лише з прихованим вводом
    І у виводі майстра немає "tol-secret-77"
    І у виводі майстра немає "wrong-pass-2"
    І у файлі налаштувань немає тексту "tol-secret-77"
    І у файлі налаштувань немає тексту "wrong-pass-2"

  Сценарій: Акаунти трекерів — трекера нема в Prowlarr, логіна не питають
    Дано Prowlarr не знає індексатор "Toloka.to"
    І людина на питання "prowlarr:account" відповідає по черзі: "toloka", ""
    Коли запускають крок "prowlarr"
    Тоді майстер завершився без помилки
    І у виводі майстра є "Toloka.to: нема в Prowlarr, пропущено."
    І майстер не питав "prowlarr:account:user"

  Сценарій: Акаунти трекерів — обидва вже додані, питання про акаунти не повторюється
    Дано Prowlarr уже має індексатори "Toloka.to, UATorrent"
    Коли запускають крок "prowlarr"
    Тоді у виводі майстра є "Toloka.to: вже додано."
    І у виводі майстра є "UATorrent: вже додано."
    І майстер не питав "prowlarr:account"
