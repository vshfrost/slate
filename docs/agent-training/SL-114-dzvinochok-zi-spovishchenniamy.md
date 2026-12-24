---
key: SL-114
title: "Дзвіночок зі сповіщеннями"
areas: [app, docs, web]
tests: 19
red: 8da3efa
pr: https://github.com/vshfrost/slate/pull/323
---

## Done when
- [ ] готове скачування, знахідка з листа, нові серії, ремукс, «Виріши за мене», помилка додавання → сповіщення
- [ ] пошук завершився, а його вікно вже закрили → «Пошук готовий»; вікно відкрите → без сповіщення
- [ ] нове з'являється без перезавантаження; видно кількість непрочитаних
- [ ] відкрив дзвіночок → усе прочитано; після перезавантаження так і лишається
- [ ] натиснув сповіщення → відповідний тайтл, пошук чи лист
- [ ] борда була закрита → пропущене чекає
- [ ] сповіщення старші за 30 днів зникають
- [ ] працює без Telegram і разом із ним
- [ ] `docs/web.md` оновлено

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- дзвіночок: лічильник
- нових ${String(count)} → на дзвіночку «${badge}», і кількість є в його назві
- нове з'являється саме, без перезавантаження
- усе прочитано — без лічильника
- сервер не відповів — борда працює, лічильника нема
- дзвіночок: вікно
- без сповіщень — «Сповіщень поки нема»
- кожне сповіщення має вид, заголовок і текст
- відкрив — усе прочитано: лічильник зник, але нові у вікні ще позначені
- після перезавантаження прочитане лишається прочитаним
- друге відкриття — вже без позначки «Нове»
- дзвіночок: куди веде сповіщення
- веде на ${where} і закриває вікно
- сповіщення без місця (ремукс) вікно не закриває й нікуди не веде
- дзвіночок: «Пошук готовий» і вікно пошуку
- вікно цього пошуку відкрите — сповіщення прибирається й лічильник не росте
- вікно закрили — «Пошук готовий» чекає в дзвіночку
- відкрите вікно іншого пошуку не глушить сповіщення про цей
- інші сповіщення про відкритий пошук (помилка додавання) лишаються

## Файли за шарами
- Тести: app/tests/acceptance/features/board_notifications.feature, app/tests/acceptance/features/download_add.feature, app/tests/acceptance/features/torrent_file_choice.feature, app/tests/acceptance/test_board_notifications.py, app/tests/acceptance/test_search.py, app/tests/acceptance/test_torrent_file.py, web/tests/browser/notices.spec.ts, web/tests/browser/support/notices.ts, web/tests/browser/support/page.ts, web/tests/browser/support/test.ts, web/tests/browser/title-open.spec.ts, web/tests/browser/windows.spec.ts
- Код: app/application/board/notices.py, app/application/chat/broadcast.py, app/application/download/add.py, app/application/download/replies.py, app/application/ports/board.py, app/application/ports/messenger.py, app/application/remux/replies.py, app/application/search/run.py, app/application/series/check.py, app/application/stream/run.py, app/application/torrent_file/start.py, app/application/waitlist/replies.py … ще 11
- Документація: docs/chat.md, docs/web-board/README.md, docs/web.md

## Коміти й файли (по порядку)
- 8da3efa `test`: app/application/ports/messenger.py, app/tests/acceptance/features/board_notifications.feature, app/tests/acceptance/features/download_add.feature, app/tests/acceptance/features/torrent_file_choice.feature, app/tests/acceptance/test_board_notifications.py, app/tests/acceptance/test_search.py, app/tests/acceptance/test_torrent_file.py, web/tests/notices.test.tsx
- 86610ba `feat`: app/application/board/notices.py, app/application/chat/broadcast.py, app/application/download/add.py, app/application/download/replies.py, app/application/ports/board.py, app/application/remux/replies.py, app/application/search/run.py, app/application/series/check.py … ще 9
- fd8b22f `test`: app/tests/acceptance/test_board_notifications.py
- f6a0d0e `feat`: web/src/Menu.tsx, web/src/notices/NoticesWindow.tsx, web/src/notices/api.ts, web/src/notices/useNotices.ts, web/src/routes.tsx
- ce48532 `test`: web/tests/notices-edge.test.tsx, web/tests/search.test.tsx, web/tests/support/title.tsx, web/tests/wall.test.tsx
- 5797274 `docs`: docs/chat.md, docs/web-board/README.md, docs/web.md
- a41fa98: app/application/waitlist/check.py, app/bootstrap/container.py, app/tests/acceptance/features/wait_check.feature, app/tests/acceptance/test_waitlist.py, app/tests/support/torrents.py, docs/waitlist.md
- c33b44c: .github/workflows/ci.yml, app/application/chat/broadcast.py, app/application/download/add.py, app/application/download/watch.py, app/application/search/check.py, app/application/torrent_file/measure.py, app/bootstrap/container.py, app/bootstrap/settings.py … ще 75
- 4b89807 `test`: web/tests/browser/notices.spec.ts, web/tests/browser/support/notices.ts, web/tests/browser/support/page.ts, web/tests/browser/support/test.ts, web/tests/browser/title-open.spec.ts, web/tests/browser/windows.spec.ts, web/tests/notices-edge.test.tsx, web/tests/notices.test.tsx
- b87e39b `docs`: docs/testing.md, docs/web.md
- 86f3f7f `docs`: docs/testing.md, docs/web.md

## Виправлення за рев'ю
—

## git show
```
git show 8da3efa
git show 86610ba
git show fd8b22f
git show f6a0d0e
git show ce48532
git show 5797274
git show a41fa98
git show c33b44c
git show 4b89807
git show b87e39b
git show 86f3f7f
```
