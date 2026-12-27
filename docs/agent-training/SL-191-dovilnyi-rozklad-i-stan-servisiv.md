---
key: SL-191
title: "Довільний розклад і стан сервісів"
areas: [app, docs, web]
tests: 12
red: 24578ce
pr: https://github.com/vshfrost/slate/pull/422
---

## Done when
- [ ] збережено 1, 3 чи 6 часів → перевірки йдуть у кожен із них (тест)
- [ ] жодного часу → відмова з поясненням (тест)
- [ ] однакові часи → відмова; порядок введення не важливий (тест)
- [ ] змінено часовий пояс → наступна перевірка рахується в ньому, також у день переведення годинника (тест)
- [ ] два часи, збережені до оновлення, працюють далі (тест)
- [ ] API кабінету віддає наступну перевірку для листа й для серіалів (тест)
- [ ] для кожного сервісу → «працює», «не відповідає», «не налаштовано» або «потрібен вхід» з порадою (тест)
- [ ] один сервіс мовчить → кабінет відкривається, решта станів є (тест)
- [ ] qBittorrent не відповідає → зайняте місце «невідомо», а не нуль (тест)
- [ ] у відповідях нема паролів, ключів і токенів (тест)
- [ ] `docs/web.md` описує розклад і стани

**Перевірка**
- [ ] CI на GitHub зелений; локально повний набір не запускаємо

## Назви тестів
- test_answer_means_service_works
- test_rejected_key_means_login_needed
- test_server_error_or_silence_means_down
- test_key_goes_in_header_to_given_path
- test_qbittorrent_refused_login_means_login_needed
- test_qbittorrent_accepted_login_means_works
- test_next_slot_before_todays_slot_is_today
- test_next_slot_at_slot_moment_is_tomorrow
- test_next_slot_on_spring_forward_day_keeps_wall_time
- test_next_slot_on_fall_back_day_keeps_wall_time
- test_next_slot_skips_time_that_does_not_exist
- Збережено три часи листа → форма показує перші два, а при збереженні третій лишається

## Файли за шарами
- Тести: app/tests/acceptance/features/board_account.feature, app/tests/acceptance/features/board_settings.feature, app/tests/acceptance/features/settings_db.feature, app/tests/acceptance/test_board_account.py, app/tests/support/services.py, app/tests/unit/application/test_service_probe.py, app/tests/unit/domain/test_cron.py, web/tests/browser/settings.spec.ts
- Код: app/application/account/desk.py, app/application/ports/account.py, app/application/settings/board.py, app/application/settings/desk.py, app/bootstrap/container.py, app/domain/jobs/cron.py, app/domain/settings/values.py, app/infrastructure/account/__init__.py, app/infrastructure/account/probe.py, app/infrastructure/http/board_account.py, web/src/account/SettingsForm.tsx
- Документація: docs/series.md, docs/waitlist.md, docs/web.md

## Коміти й файли (по порядку)
- 24578ce `test`: app/application/ports/account.py, app/domain/jobs/cron.py, app/infrastructure/account/__init__.py, app/infrastructure/account/probe.py, app/tests/acceptance/features/board_account.feature, app/tests/acceptance/features/board_settings.feature, app/tests/acceptance/features/settings_db.feature, app/tests/acceptance/test_board_account.py … ще 4
- cbf5da6 `feat`: app/application/account/desk.py, app/application/settings/board.py, app/application/settings/desk.py, app/bootstrap/container.py, app/domain/jobs/cron.py, app/domain/settings/values.py, app/infrastructure/account/probe.py, app/infrastructure/http/board_account.py
- 1d32142 `feat`: web/src/account/SettingsForm.tsx
- ac9bece `docs`: docs/series.md, docs/waitlist.md, docs/web.md
- 8805976 `test`: app/tests/acceptance/features/board_settings.feature, app/tests/acceptance/features/settings_db.feature
- 0e6918f `fix`: app/application/account/desk.py

## Виправлення за рев'ю
- 0e6918f fix: SL-191 проби сервісів кабінету йдуть по черзі: application не імпортує asyncio

## git show
```
git show 24578ce
git show cbf5da6
git show 1d32142
git show ac9bece
git show 8805976
git show 0e6918f
```
