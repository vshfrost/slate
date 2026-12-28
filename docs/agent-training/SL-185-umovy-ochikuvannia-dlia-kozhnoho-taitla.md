---
key: SL-185
title: "Умови очікування для кожного тайтла"
areas: [app, docs, web]
tests: 21
red: 115860f
pr: https://github.com/vshfrost/slate/pull/437
---

## Done when
- [ ] новий запис → умови з поточних налаштувань, автододавання ввімкнено (тест)
- [ ] у кожній категорії можна вибрати кілька значень, але не жодного (тест)
- [ ] роздільність: 720p, 1080p, 4K; діапазон: SDR, HDR, Dolby Vision; джерело: екранка, WEB-DL, Blu-ray, REMUX (тест)
- [ ] мови лише з налаштувань і в їхньому порядку; мову прибрали з налаштувань → вона не шукається, а якщо інших нема, запис просить вибрати мову (тест)
- [ ] для серіалу можна вибрати сезон; різні сезони — різні записи (тест)
- [ ] дві людини змінюють умови одночасно → другий отримує конфлікт, чужі зміни не перезаписано (тест)
- [ ] змінено налаштування → умови наявних записів не змінюються (тест)
- [ ] записи до оновлення → умови з налаштувань, автододавання вимкнено (тест)
- [ ] додано з Telegram → ті самі початкові умови, що й з борди (тест)
- [ ] лист віддає всі записи з їхнім станом, також ті, для яких уже щось знайдено (тест)
- [ ] `docs/waitlist.md` описує умови

**Перевірка**
- [ ] CI на GitHub зелений; локально повний набір не запускаємо

## Назви тестів
- test_initial_conditions_follow_min_quality_1080p
- test_initial_conditions_follow_min_quality_720p
- test_initial_conditions_follow_min_quality_4k
- test_initial_conditions_take_every_range
- test_initial_conditions_skip_screeners_when_settings_forbid_them
- test_initial_conditions_take_screeners_when_settings_allow_them
- test_initial_conditions_take_languages_in_the_order_of_settings
- test_initial_conditions_add_automatically
- test_entries_from_before_the_update_do_not_add_automatically
- test_several_values_in_every_category_can_be_chosen
- test_every_allowed_value_can_be_chosen
- test_a_category_without_values_is_refused
- test_a_value_outside_the_category_is_refused
- test_values_are_ordered_and_not_repeated
- test_chosen_languages_follow_the_order_of_settings
- test_a_language_outside_settings_is_refused
- test_a_language_removed_from_settings_is_not_searched
- test_searched_languages_follow_the_order_of_settings
- test_a_language_added_to_settings_is_not_searched_for_old_entries
- test_entry_needs_a_language_when_settings_no_longer_have_any_of_its_own
- test_entry_does_not_need_a_language_while_one_is_left

## Файли за шарами
- Тести: app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/features/migrations.feature, app/tests/acceptance/test_board_waitlist.py, app/tests/acceptance/test_migrations.py, app/tests/support/channels.py, app/tests/support/waitlist.py, app/tests/unit/domain/waitlist/test_conditions.py, web/tests/browser/support/waitlist.ts
- Код: app/application/ports/waitlist.py, app/application/waitlist/add.py, app/application/waitlist/desk.py, app/bootstrap/container.py, app/domain/waitlist/conditions.py, app/infrastructure/db/migrations/versions/0038_wait_conditions.py, app/infrastructure/db/waitlist/repository.py, app/infrastructure/db/waitlist/tables.py, app/infrastructure/http/board_waitlist.py, web/src/waitlist/api.ts, web/src/waitlist/types.ts
- Документація: docs/README.md, docs/waitlist.md

## Коміти й файли (по порядку)
- 115860f `test`: app/application/ports/waitlist.py, app/application/waitlist/add.py, app/application/waitlist/desk.py, app/domain/waitlist/conditions.py, app/infrastructure/http/board_waitlist.py, app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/features/migrations.feature, app/tests/acceptance/test_board_waitlist.py … ще 4
- 3bcf641 `feat`: app/application/ports/waitlist.py, app/application/waitlist/add.py, app/application/waitlist/desk.py, app/bootstrap/container.py, app/domain/waitlist/conditions.py, app/infrastructure/db/migrations/versions/0038_wait_conditions.py, app/infrastructure/db/waitlist/repository.py, app/infrastructure/db/waitlist/tables.py … ще 3
- 21e3133 `docs`: docs/README.md, docs/waitlist.md
- a941704 `test`: web/tests/browser/support/waitlist.ts

## Виправлення за рев'ю
—

## git show
```
git show 115860f
git show 3bcf641
git show 21e3133
git show a941704
```
