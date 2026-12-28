---
key: SL-45
title: "вебхук Jellyfin → історія переглянутого"
areas: [app, docs, e2e, infra]
tests: 11
red: ec64fba
pr: https://github.com/vshfrost/slate/pull/106
---

## Done when
- [ ] Фільм додивились (`PlaybackStop`, `PlayedToCompletion=true`), секрет правильний → запис: назва, рік, коли — BDD
- [ ] Серію додивились → один запис на серіал і сезон; наступна серія того ж сезону оновлює дату й номер останньої серії, нового запису нема — BDD
- [ ] Серія іншого сезону → окремий запис — test
- [ ] Та сама подія вдруге → нічого не змінюється — test
- [ ] Без секрету чи з хибним → 401, нічого не пишеться — test
- [ ] Перегляд не до кінця → нічого — test
- [ ] Інші події (`ItemAdded` тощо) → 2xx, нічого — test

## Назви тестів
- без секрету → 401, нічого не пишеться
- хибний секрет → 401, нічого не пишеться
- не Bearer-схема → 401
- секрет перевіряється раніше за тіло: хибне тіло без секрету → 401
- додивлений фільм з правильним секретом → запис: назва, рік, коли
- плагін шле числа й булеве рядками (шаблон у лапках) — фільм усе одно записується
- та сама подія вдруге → один запис
- наступна серія того ж сезону оновлює запис, серія іншого сезону — новий запис
- перегляд не до кінця → 2xx, нічого не пишеться
- інші події (ItemAdded) → 2xx, нічого не пишеться
- додивлена серія без номера сезону → 422, нічого не пишеться

## Коміти й файли (по порядку)
- ec64fba `test`: app/application/played/__init__.py, app/application/played/record.py, app/application/ports/played.py, app/tests/acceptance/features/played_log.feature, app/tests/acceptance/test_played.py, e2e/support/stack.ts, e2e/tests/jellyfin-webhook.spec.ts
- 205d123 `feat`: app/application/played/record.py, app/infrastructure/db/migrations/versions/0015_played.py, app/infrastructure/db/played/__init__.py, app/infrastructure/db/played/repository.py, app/infrastructure/db/played/tables.py, app/infrastructure/db/schema.py, app/infrastructure/db/unit_of_work.py
- b7ed72b `feat`: app/bootstrap/api.py, app/bootstrap/container.py, app/bootstrap/settings.py, app/infrastructure/http/jellyfin.py, docs/README.md, docs/played.md, infra/.env.example, infra/compose.yaml, infra/e2e.env

## Виправлення за рев'ю
—

## git show
```
git show ec64fba
git show 205d123
git show b7ed72b
```
