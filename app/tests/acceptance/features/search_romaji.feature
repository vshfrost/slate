# language: uk
Функціонал: Аніме-роздача з назвою ромадзі
  Ромадзі (японська назва латинкою) slate бере з TVmaze (`akas`, країна JP); без неї роздача лише з ромадзі відсівається як чужий твір.

  Передумова:
    Дано в базі є людина чату "1002"
    І TVmaze знає серіал 7 з IMDb "tt900001"
    І у TVmaze серіал 7 має сезон 1 на 13 серій
    І у TVmaze серіал 7 має назву "Tongari Boushi no Atelier" з країною "JP"

  Сценарій: Запит українською — роздача з ромадзі проходить відбір
    Дано Jellyfin знає серіал 900001 з назвами "Ательє чаклунських капелюхів" і "Witch Hat Atelier", рік 2026, постер "/atelier.jpg"
    І каталог назв — Jellyfin і TVmaze
    І Prowlarr за запитом "Ательє чаклунських капелюхів" віддає серіальні роздачі:
      | назва                                              | трекер | лінк   | сіди |
      | Tongari Boushi no Atelier (S1) (2026) WEB-DL 1080p | Toloka | atelier | 90   |
    Коли людина шукає "Ательє чаклунських капелюхів"
    Тоді у збереженому пошуку роздачі: "atelier"

  Сценарій: Запит англійською — роздача з ромадзі проходить відбір
    Дано Jellyfin знає серіал 900001 з назвами "Ательє чаклунських капелюхів" і "Witch Hat Atelier", рік 2026, постер "/atelier.jpg"
    І каталог назв — Jellyfin і TVmaze
    І Prowlarr за запитом "Witch Hat Atelier" віддає серіальні роздачі:
      | назва                                              | трекер | лінк   | сіди |
      | Tongari Boushi no Atelier (S1) (2026) WEB-DL 1080p | Toloka | atelier | 90   |
    Коли людина шукає "Witch Hat Atelier"
    Тоді у збереженому пошуку роздачі: "atelier"

  Сценарій: Роздача іншого аніме відсіяна
    Дано Jellyfin знає серіал 900001 з назвами "Ательє чаклунських капелюхів" і "Witch Hat Atelier", рік 2026, постер "/atelier.jpg"
    І каталог назв — Jellyfin і TVmaze
    І Prowlarr за запитом "Witch Hat Atelier" віддає серіальні роздачі:
      | назва                                              | трекер | лінк    | сіди |
      | Tongari Boushi no Atelier (S1) (2026) WEB-DL 1080p | Toloka | atelier | 90   |
      | Sousou no Frieren (S1) (2023) WEB-DL 1080p         | Toloka | other   | 80   |
    Коли людина шукає "Witch Hat Atelier"
    Тоді у збереженому пошуку роздачі: "atelier"

  Сценарій: Назва TVmaze не з JP на відбір не впливає
    Дано TVmaze знає серіал 8 з IMDb "tt900002"
    І у TVmaze серіал 8 має сезон 1 на 12 серій
    І у TVmaze серіал 8 має назву "Kusuriya no Hitorigoto" з країною "US"
    І Jellyfin знає серіал 900002 з назвами "Монолог травниці" і "The Apothecary Diaries", рік 2023, постер "/apothecary.jpg"
    І каталог назв — Jellyfin і TVmaze
    І Prowlarr за запитом "The Apothecary Diaries" віддає серіальні роздачі:
      | назва                                        | трекер | лінк       | сіди |
      | Kusuriya no Hitorigoto (S1) (2023) WEB-DL 1080p | Toloka | romaji     | 90   |
      | The Apothecary Diaries (S1) (2023) WEB-DL 1080p | Toloka | english    | 80   |
    Коли людина шукає "The Apothecary Diaries"
    Тоді у збереженому пошуку роздачі: "english"

  Сценарій: TVmaze не віддав назв — відбір, як без ромадзі
    Дано TVmaze не відповідає
    І Jellyfin знає серіал 900001 з назвами "Ательє чаклунських капелюхів" і "Witch Hat Atelier", рік 2026, постер "/atelier.jpg"
    І каталог назв — Jellyfin і TVmaze
    І Prowlarr за запитом "Witch Hat Atelier" віддає серіальні роздачі:
      | назва                                              | трекер | лінк    | сіди |
      | Witch Hat Atelier (S1) (2026) WEB-DL 1080p         | Toloka | english | 90   |
      | Sousou no Frieren (S1) (2023) WEB-DL 1080p         | Toloka | other   | 80   |
    Коли людина шукає "Witch Hat Atelier"
    Тоді у збереженому пошуку роздачі: "english"
