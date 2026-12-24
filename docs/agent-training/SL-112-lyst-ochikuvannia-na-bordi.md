---
key: SL-112
title: "Лист очікування на борді"
areas: [app, docs, web]
tests: 26
red: 68129ba
pr: https://github.com/vshfrost/slate/pull/304
---

## Done when
**Розділ**
- [ ] список лише незнайденого: постер, назва, рік, сезон, коли додано
- [ ] додати за назвою → підтвердити твір; той самий удруге → «вже чекаємо»
- [ ] прибрати → після підтвердження
- [ ] каталог мовчить → «не додано» з причиною

**Знайдене**
- [ ] знайшлося → зникає з розділу, з'являється на стіні з «Знайдено»; саме нічого не додається
- [ ] до рішення людини запису в журналі додавань нема
- [ ] картка знайденого → «Стрімити», «Скачати», «Ще чекаємо»
- [ ] «Ще чекаємо» → повертається в розділ
- [ ] додано → значок «з листа» лишається й потім
- [ ] тайтл уже є на стіні → один постер, а не два
- [ ] зміни з Telegram → видно на борді, і навпаки
- [ ] `docs/waitlist.md` оновлено

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- рядок має постер, назву, рік і дату додавання
- серіал показує сезон, фільм — ні
- нема постера → заглушка «Без постера»
- порожній лист: «Лист порожній», а форма додавання лишається
- питає, чи це той твір, і лише після «Так» додає
- серіал: «Чекаємо сезон N»
- «Ні» нічого не додає
- точного збігу нема → варіанти й «Жоден»; варіант і є підтвердження
- той самий твір удруге → «вже чекаємо»
- каталог мовчить → «не додано» з причиною, нічого не відправлено
- каталог не знає твору → «не додано» з причиною
- після додавання список читається знову
- питає підтвердження і нічого не робить до «Прибрати»
- підтвердження → запит і запис зникає зі списку
- «Скасувати» лишає запис і нічого не шле
- знайдене — значок «Знайдено», без «Додано з листа очікування»
- додане з листа — значок «Додано з листа очікування» лишається
- звичайний тайтл без значків листа
- значок «Знайдено» і три дії: «Стрімити», «Скачати», «Ще чекаємо»
- «Стрімити» ставить роздачу й каже, що додаємо
- «Скачати» шле дію скачування
- кілька роздач: у кожної свої «Стрімити» і «Скачати» за її номером
- «Ще чекаємо» повертає запис у лист і прибирає дії
- запис уже зник (409/404) → пояснення, а не мовчання
- картка без знайденого не має цих дій
- додане з листа — значок лишається й у картці

## Файли за шарами
- Тести: app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/test_board_waitlist.py, web/tests/board.test.tsx, web/tests/support/title.tsx, web/tests/waitlist.test.tsx
- Код: app/application/board/title.py, app/application/board/wall.py, app/application/ports/waitlist.py, app/application/ports/wall.py, app/application/waitlist/add.py, app/application/waitlist/clicks.py, app/application/waitlist/desk.py, app/application/waitlist/fulfil.py, app/application/waitlist/show.py, app/bootstrap/api.py, app/bootstrap/container.py, app/infrastructure/db/migrations/versions/0029_waitlist_board.py … ще 16
- Документація: docs/README.md, docs/waitlist.md, docs/web-board/README.md, docs/web.md

## Коміти й файли (по порядку)
- 68129ba `test`: app/application/ports/waitlist.py, app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/test_board_waitlist.py, web/tests/waitlist.test.tsx
- 8ba60d3 `feat`: app/application/ports/waitlist.py, app/application/waitlist/add.py, app/application/waitlist/clicks.py, app/application/waitlist/desk.py, app/application/waitlist/fulfil.py, app/application/waitlist/show.py, app/bootstrap/api.py, app/bootstrap/container.py … ще 4
- c3577f8 `feat`: app/application/board/title.py, app/application/board/wall.py, app/application/ports/wall.py, app/infrastructure/db/wall/repository.py, app/infrastructure/http/board_titles.py
- bce1ff2 `test`: app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/test_board_waitlist.py
- e02cc64 `feat`: web/src/Wall.tsx, web/src/api.ts, web/src/routes.tsx, web/src/title/FoundActions.tsx, web/src/title/HistoryTab.tsx, web/src/title/TitlePage.tsx, web/src/title/types.ts, web/src/waitlist/AddByName.tsx … ще 3
- c6a46c1 `test`: web/tests/board.test.tsx, web/tests/support/title.tsx
- 67f182a `docs`: docs/README.md, docs/waitlist.md, docs/web-board/README.md, docs/web.md
- f2c00e0 `fix`: app/infrastructure/db/migrations/versions/0029_waitlist_board.py, docs/web.md
- 380341a `fix`: app/application/board/title.py, app/infrastructure/http/board_titles.py

## Виправлення за рев'ю
- f2c00e0 fix: SL-112 злиття з main: міграція листа — 0029 після 0028, без задвоєних рядків у docs/web.md
- 380341a fix: SL-112 імпорти після злиття з main

## git show
```
git show 68129ba
git show 8ba60d3
git show c3577f8
git show bce1ff2
git show e02cc64
git show c6a46c1
git show 67f182a
git show f2c00e0
git show 380341a
```
