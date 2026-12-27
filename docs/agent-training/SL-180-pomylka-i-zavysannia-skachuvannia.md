---
key: SL-180
title: "Помилка й зависання скачування"
areas: [app, docs, web]
tests: 11
red: b842bf7
pr: https://github.com/vshfrost/slate/pull/420
---

## Done when
- [ ] qBittorrent повідомив про помилку торента → стан «помилка» з причиною (тест)
- [ ] файли торента зникли з диска → помилка, а не «завершено» (тест)
- [ ] нема даних понад 30 хвилин при незавершеному файлі → «зависло» (тест)
- [ ] пауза, черга чи перевірка файлів → не помилка (тест)
- [ ] нова помилка → одне сповіщення в усі канали; повторна перевірка не дублює його (тест)
- [ ] скачування відновилося → стан помилки знято (тест)
- [ ] qBittorrent не відповідає → «сервіс недоступний», окремі скачування помилковими не стають (тест)
- [ ] API картки й `/now` показують помилку (тест)
- [ ] `docs/download.md` описує стани

**Перевірка**
- [ ] CI на GitHub зелений; локально повний набір не запускаємо

## Назви тестів
- test_error_state_is_error
- test_error_is_reported_even_while_data_flows
- test_missing_files_of_unfinished_torrent_is_missing
- test_missing_files_of_finished_torrent_is_missing_not_done
- test_no_data_for_thirty_one_minutes_is_stalled
- test_no_data_for_exactly_thirty_minutes_is_not_yet_stalled
- test_data_flowing_is_not_stalled_whatever_the_idle_time
- test_unknown_idle_time_is_not_stalled
- test_finished_file_without_data_is_not_stalled
- test_pause_queue_and_checking_are_not_problems
- test_reasons_are_told_in_plain_words

## Файли за шарами
- Тести: app/tests/acceptance/features/board_progress.feature, app/tests/acceptance/features/download_problem.feature, app/tests/acceptance/features/now_list.feature, app/tests/acceptance/test_board_title.py, app/tests/acceptance/test_downloads.py, app/tests/acceptance/test_now.py, app/tests/support/torrents.py, app/tests/unit/domain/releases/test_download_problem.py
- Код: app/application/board/title.py, app/application/download/replies.py, app/application/download/watch.py, app/application/ports/messenger.py, app/application/ports/torrents.py, app/domain/releases/download_problem.py, app/infrastructure/http/board_titles.py, app/infrastructure/torrents/qbittorrent.py, web/src/notices/api.ts
- Документація: docs/download.md, docs/now.md, docs/web.md

## Коміти й файли (по порядку)
- b842bf7 `test`: app/application/ports/messenger.py, app/application/ports/torrents.py, app/domain/releases/download_problem.py, app/tests/acceptance/features/board_progress.feature, app/tests/acceptance/features/download_problem.feature, app/tests/acceptance/features/now_list.feature, app/tests/acceptance/test_board_title.py, app/tests/acceptance/test_downloads.py … ще 3
- a128c2a `feat`: app/application/board/title.py, app/application/download/replies.py, app/application/download/watch.py, app/application/ports/torrents.py, app/domain/releases/download_problem.py, app/infrastructure/http/board_titles.py, app/infrastructure/torrents/qbittorrent.py, web/src/notices/api.ts
- 387e221 `test`: app/tests/acceptance/features/board_progress.feature, app/tests/acceptance/features/download_problem.feature, app/tests/acceptance/features/now_list.feature, app/tests/acceptance/test_downloads.py
- 14dc67b `docs`: docs/download.md, docs/now.md, docs/web.md

## Виправлення за рев'ю
—

## git show
```
git show b842bf7
git show a128c2a
git show 387e221
git show 14dc67b
```
