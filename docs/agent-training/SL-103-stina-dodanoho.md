---
key: SL-103
title: "Стіна доданого"
areas: [app, docs, web]
tests: 25
red: 0c33e87
pr: https://github.com/vshfrost/slate/pull/266
---

## Done when
**Що на стіні**
- [ ] усі додані тайтли, новіші першими; повторні додавання, роздачі й сезони → один постер
- [ ] додане поза slate → теж на стіні; тимчасові перевірки → ні
- [ ] лише переглянуте, якого slate не додавав → теж на стіні
- [ ] чужа категорія qBittorrent → не показана

**Вигляд**
- [ ] постери 2:3 без проміжків: 8 колонок від 1101 px, 6 — від 1024 px
- [ ] наведення чи фокус → колір, легке збільшення й лише назва
- [ ] постера нема → заглушка «Без постера», без назви у спокої
- [ ] значки: доступно, скачується з відсотком, переглянуто; можливі кілька одночасно; для читача екрана є текст
- [ ] «ще виходить» на стіні не показується

**Стани**
- [ ] довга стіна підвантажується під час прокрутки
- [ ] TorrServer чи qBittorrent мовчить → стіна працює, про збій сказано
- [ ] `docs/web.md` оновлено

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- заголовок розділу є завжди, тайтли — посиланнями на картку в порядку відповіді
- перша частина — 48 тайтлів: limit=48 і offset=0
- постер береться з адреси відповіді й не дублює назву для читача екрана
- постера нема → заглушка «Без постера» і назва в тексті картки
- назва тайтла є текстом картки: CSS показує її лише при наведенні чи фокусі
- порожня стіна → «Тут поки нічого немає»
- доступно, скачується з відсотком і переглянуто — одночасно, кожен з текстом для читача екрана
- лише переглянуто → лише один значок
- без стану → без значків
- «ще виходить» на стіні не показується: значків листа очікування нема
- нижній край → наступна частина дописується до наявних
- усе завантажено → більше не питає
- короткий список → наступної частини не просить
- збій наступної частини → наявне лишається, є «Повторити», і повтор дописує частину
- TorrServer мовчить → стіна на місці, збій названо
- qBittorrent мовчить → стіна на місці, збій названо
- обидва мовчать → названо обидва
- усе працює → про збої нічого
- API мовчить → «Не вдалося завантажити» з «Повторити», і повтор показує стіну
- 6 колонок без проміжків від 1024 px, 8 — від 1101 px
- постер 2:3, на всю картку, без заокруглень
- у спокої холодний дуотон, а наведення й фокус повертають колір і збільшують до 1,075
- назву видно лише при наведенні чи фокусі
- значки внизу ліворуч, відступ 9 px, проміжок 4 px, при наведенні зникають, але лишаються в тексті
- фокус на картці видно контуром

## Файли за шарами
- Тести: app/tests/acceptance/features/board_wall.feature, app/tests/acceptance/test_board_wall.py, web/tests/board.test.tsx, web/tests/setup.ts, web/tests/wall.test.tsx
- Код: app/application/board/wall.py, app/application/ports/wall.py, app/bootstrap/api.py, app/bootstrap/container.py, app/domain/works/release_head.py, app/infrastructure/db/unit_of_work.py, app/infrastructure/db/wall/__init__.py, app/infrastructure/db/wall/repository.py, app/infrastructure/http/board_titles.py, web/src/Wall.tsx, web/src/api.ts, web/src/routes.tsx … ще 1
- Документація: docs/web.md

## Коміти й файли (по порядку)
- 0c33e87 `test`: app/tests/acceptance/features/board_wall.feature, app/tests/acceptance/test_board_wall.py
- 388440d `test`: app/tests/acceptance/test_board_wall.py, web/tests/board.test.tsx, web/tests/setup.ts, web/tests/wall.test.tsx
- 8d5a790 `feat`: app/application/board/wall.py, app/application/ports/wall.py, app/bootstrap/api.py, app/bootstrap/container.py, app/domain/works/release_head.py, app/infrastructure/db/unit_of_work.py, app/infrastructure/db/wall/__init__.py, app/infrastructure/db/wall/repository.py … ще 1
- fccebb0 `feat`: web/src/Wall.tsx, web/src/api.ts, web/src/routes.tsx, web/src/styles.css
- 5140d88 `docs`: docs/web.md
- 26fc14e: app/application/ports/searches.py, app/application/ports/viewing.py, app/application/search/board_view.py, app/application/search/check.py, app/application/search/clicks.py, app/application/search/desk.py, app/application/search/replies.py, app/application/search/run.py … ще 26
- 2aa5322: app/bootstrap/api.py
- bdb1518 `feat`: web/src/api.ts

## Виправлення за рев'ю
- 2aa5322 Fix import order after merge

## git show
```
git show 0c33e87
git show 388440d
git show 8d5a790
git show fccebb0
git show 5140d88
git show 26fc14e
git show 2aa5322
git show bdb1518
```
