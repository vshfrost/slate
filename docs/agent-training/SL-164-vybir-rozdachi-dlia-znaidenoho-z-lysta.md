---
key: SL-164
title: "Вибір роздачі для знайденого з листа"
areas: [app, docs, web]
tests: 6
red: 0f701c2
pr: https://github.com/vshfrost/slate/pull/382
---

## Done when
- [ ] сповіщення про знайдене → відкриває картку з роздачами й кнопками «Стрімити» та «Скачати» (тест)
- [ ] роздачі ті самі, що дав би звичайний пошук цього твору: групи за мовами й поради (тест)
- [ ] нічого не натиснуто → тайтл лишається в листі (тест)
- [ ] роздачу додано → тайтл зникає з листа (тест)
- [ ] додати не вдалося → тайтл лишається, причину видно (тест)
- [ ] «Ще чекаємо» → працює, як зараз (тест)
- [ ] `docs/waitlist.md` описує новий порядок

**Перевірка**
- [ ] CI на GitHub зелений; локально повний набір не запускаємо

## Назви тестів
- картка знайденого: видача пошуку
- групи за мовами, поради й відзнаки — як у видачі пошуку
- кожна роздача видачі має «Стрімити» і «Скачати»
- «Скачати» роздачу іншої мови шле її номер із видачі
- нічого не натиснуто — жодного запису на сервер
- додати не вдалося — причина на картці, кнопки лишаються

## Файли за шарами
- Тести: app/tests/acceptance/features/board_notifications.feature, app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/test_board_notifications.py, app/tests/acceptance/test_board_waitlist.py, web/tests/browser/waitlist.spec.ts
- Код: app/application/board/notices.py, app/application/board/title.py, app/application/board/wall.py, app/application/ports/waitlist.py, app/application/waitlist/check.py, app/application/waitlist/clicks.py, app/application/waitlist/desk.py, app/infrastructure/db/search/codec.py, app/infrastructure/db/search/repository.py, app/infrastructure/db/waitlist/repository.py, app/infrastructure/http/board_searches.py, app/infrastructure/http/board_titles.py … ще 2
- Документація: docs/waitlist.md

## Коміти й файли (по порядку)
- 0f701c2 `test`: app/application/ports/waitlist.py, app/tests/acceptance/features/board_notifications.feature, app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/test_board_notifications.py, app/tests/acceptance/test_board_waitlist.py, web/tests/browser/waitlist.spec.ts
- 95043be `feat`: app/application/board/notices.py, app/application/board/title.py, app/application/board/wall.py, app/application/waitlist/check.py, app/application/waitlist/clicks.py, app/application/waitlist/desk.py, app/infrastructure/db/search/codec.py, app/infrastructure/db/search/repository.py … ще 5
- d56cbc2 `test`: app/tests/acceptance/features/board_notifications.feature, app/tests/acceptance/features/board_waitlist.feature
- 09e8e05 `docs`: docs/waitlist.md

## Виправлення за рев'ю
—

## git show
```
git show 0f701c2
git show 95043be
git show d56cbc2
git show 09e8e05
```
