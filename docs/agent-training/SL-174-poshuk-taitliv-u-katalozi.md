---
key: SL-174
title: "Пошук тайтлів у каталозі"
areas: [app, docs]
tests: 7
red: 674ba01
pr: https://github.com/vshfrost/slate/pull/417
---

## Done when
- [ ] назва українською або англійською → до 10 тайтлів, найкращі збіги перші (тест)
- [ ] назва з роком → тайтл цього року перший (тест)
- [ ] кожен тайтл має TMDB id, тип, назву, рік і постер; постера нема → `null` (тест)
- [ ] тайтл у колекції або в листі очікування → відповідь це показує (тест)
- [ ] нічого не знайдено → порожній список, а не помилка (тест)
- [ ] каталог не відповідає → окрема зрозуміла помилка, а не порожній список (тест)
- [ ] порожній запит → відмова з поясненням, до каталогу запиту нема (тест)
- [ ] лист очікування і `.torrent` шукають тайтли, як раніше (наявні тести)
- [ ] `docs/search.md` і `docs/web.md` описують запит

**Перевірка**
- [ ] CI на GitHub зелений; локально повний набір не запускаємо

## Назви тестів
- test_exact_name_goes_before_a_longer_one
- test_exact_name_ignores_case
- test_name_that_starts_with_the_query_goes_before_a_looser_match
- test_year_from_the_query_goes_first_even_before_an_exact_name
- test_equal_matches_keep_the_catalog_order
- test_year_that_nobody_has_changes_nothing
- test_nothing_found_is_an_empty_list

## Файли за шарами
- Тести: app/tests/acceptance/features/board_catalog_search.feature, app/tests/acceptance/test_board_catalog_search.py, app/tests/support/search.py, app/tests/unit/application/test_catalog_rank.py
- Код: app/application/board/catalog_search.py, app/bootstrap/api.py, app/bootstrap/container.py, app/domain/search/errors.py, app/infrastructure/http/board_catalog.py, app/infrastructure/http/errors.py
- Документація: docs/search.md, docs/web.md

## Коміти й файли (по порядку)
- 674ba01 `test`: app/application/board/catalog_search.py, app/tests/acceptance/features/board_catalog_search.feature, app/tests/acceptance/test_board_catalog_search.py, app/tests/support/search.py, app/tests/unit/application/test_catalog_rank.py
- dfbe667 `feat`: app/application/board/catalog_search.py, app/bootstrap/api.py, app/bootstrap/container.py, app/domain/search/errors.py, app/infrastructure/http/board_catalog.py, app/infrastructure/http/errors.py, docs/search.md, docs/web.md

## Виправлення за рев'ю
—

## git show
```
git show 674ba01
git show dfbe667
```
