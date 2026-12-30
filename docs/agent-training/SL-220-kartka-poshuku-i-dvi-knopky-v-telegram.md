---
key: SL-220
title: "Картка пошуку й дві кнопки в Telegram"
areas: [app, docs, e2e]
tests: 16
red: 041d801
pr: https://github.com/vshfrost/slate/pull/490
---

## Done when
**Картка результату**
- [ ] результат пошуку → одне rich-повідомлення (`sendRichMessage`): постер, назва з роком H3, назва мови H5; рядка `slate · info` і номерів нема (тест)
- [ ] мова має ▶️ і ⬇️ → дві кнопки в одному ряду: ліворуч синя (`primary`) `4K · ▶️ стрім`, праворуч нейтральна `4K DV · ⬇️ 66 ГБ`; пояснення під ними нема (тест)
- [ ] мова має лише одну дію → одна кнопка на всю ширину; ряд без `align` (тест)
- [ ] одна кнопка, а краща роздача не влазить → під кнопкою текст «Є 4K Dolby Vision, 66,3 ГБ — бракує місця: лишилося 20 ГБ» (тест)
- [ ] одна кнопка ▶️, а 4K для стріму нема → під кнопкою «4K для стріму нема» (тест)
- [ ] кнопок нема, є лише роздача, що не влазить → назва мови й текст про місце (тест)
- [ ] на кнопці Dolby Vision → `DV`; у тексті — повна назва (тест)
…

## Назви тестів
- test_a_language_with_one_action_has_one_button_without_a_number
- test_a_language_with_stream_and_download_has_two_buttons_in_one_row
- test_a_download_button_shows_one_decimal_for_a_small_size
- test_a_language_without_stream_has_only_the_download_button
- test_every_language_has_its_own_heading_and_buttons
- test_a_better_download_that_does_not_fit_is_said_under_the_button
- test_without_buttons_the_language_has_its_name_and_the_space_text
- test_a_stream_without_4k_says_so_under_the_button
- test_a_card_with_a_language_has_the_or_heading_before_waiting
- test_nothing_found_has_the_reason_and_waiting_without_the_or_heading
- test_the_best_download_outside_the_groups_has_its_own_heading_and_button
- test_doubtful_names_trailers_warnings_and_checking_stay_text
- test_every_card_button_does_what_its_number_did
- test_the_waiting_button_is_neutral_and_does_what_it_did
- test_only_the_stream_button_is_blue
- test_results_keep_the_old_text_and_numbers_for_the_board_and_other_channels

## Файли за шарами
- Тести: app/tests/acceptance/features/channels_card.feature, app/tests/acceptance/features/now_list.feature, app/tests/acceptance/features/now_numbers.feature, app/tests/acceptance/features/search_first_result.feature, app/tests/acceptance/features/setup_telegram.feature, app/tests/acceptance/features/telegram_card.feature, app/tests/acceptance/features/telegram_find_button.feature, app/tests/acceptance/test_channels_card.py … ще 15
- Код: app/application/chat/broadcast.py, app/application/chat/commands.py, app/application/chat/use_cases.py, app/application/download/progress.py, app/application/ports/board.py, app/application/ports/messenger.py, app/application/ports/setup.py, app/application/search/replies.py … ще 16
- Документація: docs/chat.md, docs/now.md, docs/search.md, docs/setup.md

## Коміти й файли (по порядку)
- 041d801 `test`: app/application/chat/commands.py, app/application/ports/board.py, app/application/ports/messenger.py, app/application/search/replies.py, app/tests/acceptance/features/channels_card.feature, app/tests/acceptance/features/now_list.feature … ще 12
- f699d8e `feat`: app/application/chat/broadcast.py, app/application/ports/messenger.py, app/application/ports/setup.py, app/application/search/replies.py, app/application/search/run.py, app/infrastructure/db/board/repository.py … ще 2
- 313aa89 `feat`: app/infrastructure/media/poster_frame.py, app/infrastructure/telegram/api.py, app/infrastructure/telegram/card.py, app/infrastructure/telegram/messenger.py
- 67b94d5 `feat`: app/application/chat/commands.py, app/application/chat/use_cases.py, app/application/download/progress.py, app/application/setup/steps.py, app/infrastructure/setup/telegram.py, app/infrastructure/telegram/keyboard.py
- 618dbab `test`: app/tests/acceptance/test_telegram_card.py, app/tests/support/bot_api.py
- 1c37363 `test`: app/tests/acceptance/features/now_numbers.feature, app/tests/acceptance/features/search_first_result.feature, app/tests/acceptance/features/telegram_find_button.feature, app/tests/acceptance/test_telegram_find.py, app/tests/unit/application/test_search_card.py
- 6abe378 `test`: app/tests/acceptance/features/telegram_card.feature
- bf0b550 `docs`: docs/chat.md, docs/now.md, docs/search.md, docs/setup.md
… ще 3

## Виправлення за рев'ю
—

## git show
```
git show 041d801
git show f699d8e
git show 313aa89
git show 67b94d5
git show 618dbab
git show 1c37363
git show 6abe378
git show bf0b550
… ще 3
```
