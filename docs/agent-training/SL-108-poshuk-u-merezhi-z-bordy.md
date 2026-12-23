---
key: SL-108
title: "Пошук у мережі з борди"
areas: [app, docs, web]
tests: 33
red: c7673d4
pr: https://github.com/vshfrost/slate/pull/265
---

## Done when
**Пошук**
- [ ] кнопка «Знайти в мережі» чи Enter → пошук; саме введення тексту трекерів не чіпає
- [ ] той самий відбір, групи за мовами й поради, що в Telegram
- [ ] під час пошуку → «Перевірено N зі M»; оновлення сторінки пошук не губить
- [ ] два пошуки одночасно не плутаються

**Відзнаки**
- [ ] швидкість роздачі щонайменше вдвічі більша за потрібну → відзнака «Найстабільніший стрім»; її мають усі такі роздачі будь-якою мовою, також серед «Інших варіантів»
- [ ] запас від 1,3 до 2 → без відзнаки, попередження про можливі паузи
- [ ] швидкість чи потреба невідома → без відзнаки стріму
- [ ] «Найкраще для скачування» → одна найякісніша роздача з порадою «скачати», яка влізе на диск; серед усіх мов
- [ ] рядок показує якість, швидкість, потребу, розмір і причину

**Дії**
- [ ] «Стрімити» чи «Скачати» в рядку → додає
- [ ] тайтл уже на телевізорі → підказка «Уже на телевізорі» й усі знайдені роздачі; іншу роздачу чи сезон можна додати
- [ ] саме ця роздача вже додана → рядок каже про це, дубля нема
- [ ] «Інші варіанти» → решта роздач; неперевірена чи непридатна → спершу питання
- [ ] «Чекати» → підтвердження твору й лист очікування
- [ ] нічого, помилка чи пошук старший за 24 год → зрозумілий текст
- [ ] Telegram підключено → результат приходить і туди; додали там → борда показує «додано»
- [ ] лінка роздачі й ключа трекера у відповіді API нема
- [ ] `docs/search.md` оновлено

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- лупа в меню відкриває поле з підписом і кнопку «Знайти в мережі»
- саме введення тексту нічого не питає в мережі
- кнопка «Знайти в мережі» запускає пошук і веде на його адресу
- Enter у полі теж запускає пошук
- порожнє поле: Enter і кнопка нічого не шлють
- сервер відмовив — текст помилки біля поля, вікно лишається
- оновлення сторінки: пошук читається за адресою
- шукає — «Шукаю в мережі…», потім «Перевірено N зі M» зі смугою
- готовий пошук більше не опитується
- пошук не знайдено (404) — зрозумілий текст і лист очікування не пропонується
- збій пошуку — текст помилки
- нічого не знайдено — текст сервера й «Чекати»
- пошук старший за добу — текст сервера, дій нема
- «Закрити» веде на борду
- групи за мовами з заголовками й рядками
- рядок показує відзнаку, швидкість, потребу, розмір і причину
- відзнака є в усіх мовах і серед «Інших варіантів»
- запас від 1,3 до 2 — без відзнаки, з попередженням про паузи
- швидкість чи потреба невідома — це видно, відзнаки нема
- «Найкраще для скачування» — одна позначка, дія «Скачати»
- «Інші варіанти» спершу згорнуті
- тайтл уже на телевізорі — підказка й усі роздачі
- роздача, яку вже додано, каже про це й не має кнопки дії
- «Стрімити» шле дію рядка й показує, що роздачу додають
- «Скачати» шле дію download
- сервер каже, що роздача вже додана, — рядок показує позначку, дубля нема
- неперевірена роздача — спершу питання «Стрімити, скачати чи ні?»
- відповідь «Ні» на питання нічого не додає
- збій додавання — текст помилки біля рядка
- «Чекати» питає, чи це той твір, і «Так» додає в лист очікування
- точного збігу нема — вибір із варіантів
- твір уже в листі — це сказано
- каталог не відповідає — текст сервера, нічого не додано

## Файли за шарами
- Тести: app/tests/acceptance/features/board_search.feature, app/tests/acceptance/features/board_search_actions.feature, app/tests/acceptance/test_board_search.py, web/tests/search.test.tsx
- Код: app/application/ports/searches.py, app/application/ports/viewing.py, app/application/search/board_view.py, app/application/search/check.py, app/application/search/clicks.py, app/application/search/desk.py, app/application/search/replies.py, app/application/search/run.py, app/application/waitlist/add.py, app/bootstrap/api.py, app/bootstrap/container.py, app/domain/search/errors.py … ще 14
- Документація: docs/README.md, docs/search.md, docs/web-board/README.md, docs/web.md

## Коміти й файли (по порядку)
- c7673d4 `test`: app/tests/acceptance/features/board_search.feature, app/tests/acceptance/features/board_search_actions.feature, app/tests/acceptance/test_board_search.py
- f32b5a2 `test`: web/tests/search.test.tsx
- bc71851 `feat`: app/application/ports/searches.py, app/application/ports/viewing.py, app/application/search/board_view.py, app/application/search/check.py, app/application/search/clicks.py, app/application/search/desk.py, app/application/search/replies.py, app/application/search/run.py … ще 8
- e776474 `test`: app/tests/acceptance/features/board_search.feature, app/tests/acceptance/features/board_search_actions.feature, app/tests/acceptance/test_board_search.py
- ed7076a `feat`: web/src/Menu.tsx, web/src/routes.tsx, web/src/search/Results.tsx, web/src/search/RowItem.tsx, web/src/search/SearchPage.tsx, web/src/search/SearchPanel.tsx, web/src/search/Wait.tsx, web/src/search/api.ts … ще 2
- e184d5b `docs`: docs/README.md, docs/search.md, docs/web-board/README.md, docs/web.md

## Виправлення за рев'ю
—

## git show
```
git show c7673d4
git show f32b5a2
git show bc71851
git show e776474
git show ed7076a
git show e184d5b
```
