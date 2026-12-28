---
key: SL-186
title: "Перевірка листа за умовами тайтла"
areas: [app, docs]
tests: 30
red: ffd0c67
pr: https://github.com/vshfrost/slate/pull/440
---

## Done when
- [ ] роздача відповідає всім категоріям → підходить; хоч одній не відповідає → ні (тест)
- [ ] формат чи бітрейт, який телевізор не тягне, → не підходить, навіть для скачування (тест)
- [ ] порядок: звичайна версія над екранкою, далі роздільність, HDR, джерело, потім пріоритет мов (тест)
- [ ] 4K SDR і 1080p Dolby Vision → краща 4K SDR (тест)
- [ ] 4K іншою вибраною мовою і 1080p першою мовою → краща 4K (тест)
- [ ] «Перевірити зараз» → перевірка стартує одразу, розклад не зсувається (тест)
- [ ] ручна й планова перевірки збіглися → одна перевірка, обидві бачать її хід (тест)
- [ ] умови змінили під час перевірки → результат за старими умовами не застосовується, стартує нова (тест)
- [ ] запис прибрали під час перевірки → нічого не пропонується (тест)
- [ ] автододавання вимкнене → одна найкраща пропонується людині, інші варіанти згадано (тест)
- [ ] нічого не знайдено → запис чекає далі, видно час останньої перевірки (тест)
- [ ] трекери не відповіли → помилка з причиною, а не «нічого не знайдено» (тест)
- [ ] перезапуск посеред перевірки → вона завершується без дубля сповіщення (тест)
- [ ] `docs/waitlist.md` описує вибір і порядок якості

**Перевірка**
- [ ] CI на GitHub зелений; локально повний набір не запускаємо

## Назви тестів
- test_row_is_described_in_the_terms_of_the_conditions
- test_screen_hdr_is_one_of_three_ranges
- test_source_is_one_of_four_sources
- test_streamable_row_is_picked_with_the_stream_mark
- test_row_for_download_only_is_still_a_pick
- test_row_the_tv_cannot_play_is_not_picked_even_for_download
- test_only_row_the_tv_cannot_play_gives_no_pick
- test_row_that_asks_for_a_better_release_is_not_picked
- test_row_that_does_not_fit_the_conditions_is_not_picked
- test_unchecked_row_is_not_picked
- test_picks_go_best_first
- test_pick_language_is_the_first_of_the_conditions_the_row_has
- test_language_priority_breaks_a_tie_between_rows
- test_language_removed_from_settings_is_not_a_pick_language
- test_release_matching_every_category_fits
- test_release_missing_one_category_does_not_fit
- test_one_match_inside_a_category_is_enough
- test_release_without_known_language_does_not_fit
- test_regular_release_beats_screener_of_higher_resolution
- test_higher_resolution_beats_better_range
- test_4k_sdr_beats_1080p_dolby_vision
- test_range_decides_when_resolution_is_equal
- test_dolby_vision_beats_hdr_when_resolution_is_equal
- test_source_decides_when_resolution_and_range_are_equal
- test_4k_in_second_language_beats_1080p_in_first_language
- test_first_language_wins_when_quality_is_equal
- test_language_order_is_the_order_of_the_conditions
- test_best_ignores_releases_that_do_not_fit
- test_nothing_fits_means_no_best
- test_preference_puts_screener_below_every_regular_release

## Файли за шарами
- Тести: app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/features/wait_changes.feature, app/tests/acceptance/features/wait_conditions.feature, app/tests/acceptance/features/wait_guards.feature, app/tests/acceptance/features/wait_language.feature, app/tests/acceptance/features/wait_manual.feature, app/tests/acceptance/features/wait_quality.feature, app/tests/acceptance/test_board_waitlist.py, app/tests/acceptance/test_waitlist.py, app/tests/unit/application/test_wait_choice.py, app/tests/unit/domain/waitlist/test_choice.py
- Код: app/application/ports/waitlist.py, app/application/search/replies.py, app/application/search/run.py, app/application/waitlist/check.py, app/application/waitlist/choice.py, app/application/waitlist/desk.py, app/application/waitlist/now.py, app/bootstrap/container.py, app/domain/waitlist/choice.py, app/infrastructure/db/migrations/versions/0040_wait_check_state.py, app/infrastructure/db/waitlist/repository.py, app/infrastructure/db/waitlist/tables.py … ще 1
- Документація: docs/search.md, docs/waitlist.md

## Коміти й файли (по порядку)
- ffd0c67 `test`: app/application/ports/waitlist.py, app/application/waitlist/choice.py, app/application/waitlist/desk.py, app/application/waitlist/now.py, app/domain/waitlist/choice.py, app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/features/wait_changes.feature, app/tests/acceptance/features/wait_conditions.feature … ще 7
- 9edb4bc `feat`: app/application/ports/waitlist.py, app/application/search/replies.py, app/application/search/run.py, app/application/waitlist/check.py, app/application/waitlist/choice.py, app/application/waitlist/desk.py, app/application/waitlist/now.py, app/bootstrap/container.py … ще 5
- d576e75 `docs`: docs/search.md, docs/waitlist.md
- 28b6823 `test`: app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/features/wait_guards.feature, app/tests/acceptance/test_waitlist.py
- 5114ab4 `test`: app/tests/unit/application/test_wait_choice.py
- 600e1cf `fix`: app/application/waitlist/choice.py

## Виправлення за рев'ю
- 600e1cf fix: SL-186 вибір листа не бере мову запису, якої нема в налаштуваннях: DeliverWait більше не падає з KeyError

## git show
```
git show ffd0c67
git show 9edb4bc
git show d576e75
git show 28b6823
git show 5114ab4
git show 600e1cf
```
