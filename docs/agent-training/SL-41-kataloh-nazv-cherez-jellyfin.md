---
key: SL-41
title: "Каталог назв через Jellyfin"
areas: [app, docs, e2e, infra]
tests: 15
red: 154fb6d
pr: https://github.com/vshfrost/slate/pull/105
---

## Done when
- [ ] Запит «Дюна» → друга назва «Dune», постер, id TMDB `438631`: пошук мовою запиту, друга мова — за id — BDD проти фейкового Jellyfin
- [ ] Запит латиницею «The Last of Us» → українська назва «Останні з нас» — BDD
- [ ] Шукаються фільми й серіали; першим береться твір, назва якого точно збігається із запитом без урахування регістру; кілька точних → фільм перед серіалом; точного нема → перший фільм, далі перший серіал — unit
- [ ] Постер у розмірі `w500`, а не `original` — unit
- [ ] У серіалу нема року випуску → рік з дати прем'єри — unit
- [ ] Jellyfin не відповідає або ключа нема → як зараз, коли каталог недоступний: пошук лише назвою з чату з приміткою, лист очікування — «не додано» — BDD
- [ ] Ключа TMDB нема → тривалість і серії «невідомо», порада за роздільністю — BDD

## Назви тестів
- test_exact_name_wins_over_an_earlier_partial_one
- test_exact_name_ignores_case
- test_exact_movie_goes_before_exact_series
- test_exact_series_wins_over_a_partial_movie
- test_no_exact_name_takes_the_first_movie
- test_no_exact_name_and_no_movies_takes_the_first_series
- test_a_result_without_tmdb_id_is_skipped
- test_nothing_found_is_none
- test_poster_original_becomes_w500
- test_poster_of_another_host_is_kept
- test_missing_poster_is_none
- test_year_is_the_production_year
- test_series_without_production_year_takes_the_premiere_year
- test_year_is_unknown_without_both
- Jellyfin відповідає 500 → пошук триває, у чаті попередження

## Файли за шарами
- Тести: app/tests/acceptance/features/search_jellyfin_catalog.feature, app/tests/acceptance/test_search.py, app/tests/support/jellyfin_catalog.py, app/tests/support/search.py, app/tests/unit/domain/search/test_catalog_pick.py, e2e/tests/search.spec.ts
- Код: app/bootstrap/container.py, app/bootstrap/settings.py, app/domain/search/catalog_pick.py, app/infrastructure/media/http.py, app/infrastructure/media/jellyfin_catalog.py, e2e/fakes/fake-jellyfin.mjs, e2e/support/stack.ts
- Конфіг: infra/compose.yaml
- Документація: docs/search.md

## Виправлення за рев'ю
—

## git show
```
git show 154fb6d
git show 17c5223
git show 399261c
git show 2a27c28
```
