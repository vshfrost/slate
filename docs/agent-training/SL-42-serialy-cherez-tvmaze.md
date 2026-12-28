---
key: SL-42
title: "серіали через TVmaze"
areas: [app, docs, e2e, infra]
tests: 9
red: 6258abe
pr: https://github.com/vshfrost/slate/pull/112
---

## Done when
- [ ] Серіал з IMDb-id → кількість серій сезону з TVmaze (сезон 1 = 9) → роздача на 9 серій повна — BDD з фейковим TVmaze
- [ ] Анонсований сезон без кількості серій → найновіший сезон = 3, кількість серій «невідомо» — BDD
- [ ] Тривалість серії = `averageRuntime` (61) → порада рахує бітрейт — test
- [ ] IMDb-id нема → пошук у TVmaze за TVDB-id; нема обох → «невідомо» — test
- [ ] TVmaze не відповідає або 404 → «невідомо», пошук не падає — test

## Назви тестів
- Серіал з IMDb-id — серій сезону з TVmaze, роздача на 9 серій повна
- Анонсований сезон без кількості серій — найновіший сезон 3
- Анонсований сезон без кількості серій — кількість серій невідома
- Тривалість серії — averageRuntime, порада рахує бітрейт
- IMDb-id нема — пошук у TVmaze за TVDB-id
- Нема ні IMDb-id, ні TVDB-id — «невідомо», TVmaze не питають
- TVmaze не відповідає — «невідомо», пошук не падає
- TVmaze не знає серіал (404) — «невідомо», пошук не падає
- TVmaze не відповідає — у лист очікування не додано

## Коміти й файли (по порядку)
- 6258abe `test`: app/infrastructure/media/jellyfin_catalog.py, app/infrastructure/media/tvmaze.py, app/tests/acceptance/features/search_tvmaze.feature, app/tests/acceptance/test_search.py, app/tests/support/jellyfin_catalog.py, app/tests/support/tvmaze.py, e2e/fakes/fake-tvmaze.mjs, e2e/support/stack.ts
- 2eb59e1 `feat`: app/bootstrap/container.py, app/bootstrap/settings.py, app/domain/search/catalog_pick.py, app/infrastructure/media/http.py, app/infrastructure/media/jellyfin_catalog.py, app/infrastructure/media/tvmaze.py, infra/.env.example, infra/compose.e2e.yaml, infra/compose.yaml, infra/e2e.env
- bb71d95 `docs`: docs/search.md, docs/series.md, docs/testing.md, docs/waitlist.md

## Виправлення за рев'ю
—

## git show
```
git show 6258abe
git show 2eb59e1
git show bb71d95
```
