---
key: SL-105
title: "Стан серіалу в картці"
areas: [app, docs, web]
tests: 19
red: 6ef4ad1
pr: https://github.com/vshfrost/slate/pull/290
---

## Done when
- [ ] TVmaze каже, що серіал триває (`Running`) → у картці «ще виходить»; завершений чи невідомо → без позначки
- [ ] на стіні позначки «ще виходить» нема
- [ ] статус оновлюється разом із перевіркою серіалів; TVmaze мовчить → лишається попередній
- [ ] неповний серіал → «5 з 10»; нові серії й роздача, що не оновлюється, позначені
- [ ] кілька сезонів → стан показано для вибраного
- [ ] «Перестати стежити» → після підтвердження; торент лишається
- [ ] додивлене → дата; серіал — сезон і остання серія
- [ ] `docs/series.md`, `docs/watched.md` оновлено

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- test_status_running_means_still_airing
- test_status_ended_means_not_airing
- test_status_to_be_determined_means_not_airing
- серіал триває → у стані «Ще виходить»
- завершений чи невідомо → без позначки
- на стіні позначки «ще виходить» нема
- неповний серіал → «5 з 10»
- нові серії позначені числом
- роздача, що не оновлюється, позначена
- без нових серій і зі свіжою роздачею — лише «5 з 10»
- роздача без стеження → стану серіалу й кнопки нема
- кілька сезонів → стан показано для вибраного
- натискання лише питає, нічого не змінює
- «Скасувати» закриває вікно без запиту
- підтвердження знімає стеження, і стан серіалу зникає
- збій сервера → сказано, стан лишається
- додивлений фільм → дата
- додивлений серіал → дата, сезон і остання серія
- нічого не переглянуто → рядка нема

## Файли за шарами
- Тести: app/tests/acceptance/features/board_title_series.feature, app/tests/acceptance/features/series_status.feature, app/tests/acceptance/test_board_title.py, app/tests/acceptance/test_channels_delivery.py, app/tests/acceptance/test_series.py, app/tests/support/search.py, app/tests/support/tvmaze.py, app/tests/unit/test_tvmaze_status.py, web/tests/support/title.tsx, web/tests/title-series.test.tsx
- Код: app/application/board/title.py, app/application/board/wall.py, app/application/ports/media.py, app/application/ports/series.py, app/application/ports/wall.py, app/application/ports/works.py, app/application/series/check.py, app/application/series/register.py, app/application/series/status.py, app/application/series/unwatch.py, app/bootstrap/api.py, app/bootstrap/container.py … ще 13
- Документація: docs/series.md, docs/watched.md, docs/web-board/README.md, docs/web.md

## Коміти й файли (по порядку)
- 6ef4ad1 `test`: app/application/ports/media.py, app/application/ports/wall.py, app/application/ports/works.py, app/application/series/check.py, app/infrastructure/db/works/repository.py, app/infrastructure/media/jellyfin_catalog.py, app/infrastructure/media/tvmaze.py, app/tests/acceptance/features/board_title_series.feature … ще 9
- aa85999 `feat`: app/application/board/title.py, app/application/board/wall.py, app/application/ports/series.py, app/application/ports/wall.py, app/application/series/check.py, app/application/series/register.py, app/application/series/status.py, app/application/series/unwatch.py … ще 11
- bf45168 `feat`: web/src/title/SeriesStatus.tsx, web/src/title/TitlePage.tsx, web/src/title/format.ts, web/src/title/types.ts
- 023bf9e `docs`: docs/series.md, docs/watched.md, docs/web-board/README.md, docs/web.md

## Виправлення за рев'ю
—

## git show
```
git show 6ef4ad1
git show aa85999
git show bf45168
git show 023bf9e
```
