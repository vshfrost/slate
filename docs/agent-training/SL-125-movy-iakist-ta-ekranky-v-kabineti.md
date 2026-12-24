---
key: SL-125
title: "Мови, якість та екранки в кабінеті"
areas: [app, docs, web]
tests: 14
red: 4bc0487
pr: https://github.com/vshfrost/slate/pull/305
---

## Done when
**Зберігання**
- [ ] нічого не задано → мови: українська, російська; якість: 1080p; екранки: ні
- [ ] усі три живуть лише в базі, у `slate.env` їх нема
- [ ] порядок мов зберігається; `uk` і `ukr` — та сама мова; повтор прибирається
- [ ] порожній список або невідомий код мови → пояснення, не збережено
- [ ] якість не 4K, 1080p чи 720p → пояснення, не збережено

**Імпорт**
- [ ] імпорт зі старого агента (`slate setup import`), а списку мов у базі ще нема → записується: українська, російська, англійська, іспанська
- [ ] список у базі вже є → імпорт його не змінює

**Форма**
- [ ] мови можна додати, прибрати й переставити
- [ ] найнижчу якість можна вибрати: 4K, 1080p або 720p; екранки — так або ні
- [ ] «Зберегти» й «Скасувати» діють і для цих полів
- [ ] `docs/setup.md`, `docs/import.md`, `docs/web.md` оновлено

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- мови, найнижча якість і екранки — з чинними значеннями, мови в збереженому порядку
- якість можна вибрати лише з 4K, 1080p і 720p
- мову додають: вона стає в кінець списку й іде в запиті
- мова, що вже в списку, не пропонується для додавання вдруге
- мову прибирають: решта лишається в порядку
- мову переставляють нижче й вище
- перша мова не йде вище, остання — нижче
- мова, якої нема в короткому переліку, показується кодом і зберігається
- усі мови прибрано → пояснення біля списку, на сервер нічого не йде
- «Зберегти» надсилає якість і екранки, кабінет показує мови, якість і екранки
- кабінет показує мови, якість і екранки до редагування
- сервер відмовив щодо мов (422) → його текст біля списку мов
- сервер відмовив щодо якості (422) → його текст біля поля якості
- «Скасувати» повертає мови, якість і екранки, нічого не надсилає

## Файли за шарами
- Тести: app/tests/acceptance/features/board_settings.feature, app/tests/acceptance/features/legacy_import_languages.feature, app/tests/acceptance/features/settings_db.feature, app/tests/acceptance/test_board_settings.py, app/tests/acceptance/test_legacy_import.py, app/tests/acceptance/test_settings.py, web/tests/account.test.tsx, web/tests/prowlarr.test.tsx, web/tests/qbittorrent.test.tsx, web/tests/settings.test.tsx
- Код: app/application/legacy/import_legacy.py, app/application/ports/legacy.py, app/application/settings/desk.py, app/domain/settings/values.py, app/infrastructure/http/board_account.py, app/infrastructure/http/board_settings.py, web/src/account/AccountPage.tsx, web/src/account/SettingsForm.tsx, web/src/account/languages.ts, web/src/account/types.ts
- Документація: docs/import.md, docs/setup.md, docs/web.md

## Коміти й файли (по порядку)
- 4bc0487 `test`: app/application/ports/legacy.py, app/application/settings/desk.py, app/domain/settings/values.py, app/tests/acceptance/features/board_settings.feature, app/tests/acceptance/features/legacy_import_languages.feature, app/tests/acceptance/features/settings_db.feature, app/tests/acceptance/test_board_settings.py, app/tests/acceptance/test_legacy_import.py … ще 5
- a7d1176 `feat`: app/application/legacy/import_legacy.py, app/application/settings/desk.py, app/domain/settings/values.py, app/infrastructure/http/board_account.py, app/infrastructure/http/board_settings.py, web/src/account/AccountPage.tsx, web/src/account/SettingsForm.tsx, web/src/account/languages.ts … ще 1
- af3a5bf `docs`: docs/import.md, docs/setup.md, docs/web.md
- 85f9bfc `test`: app/tests/acceptance/features/settings_db.feature, app/tests/acceptance/test_settings.py

## Виправлення за рев'ю
—

## git show
```
git show 4bc0487
git show a7d1176
git show af3a5bf
git show 85f9bfc
```
