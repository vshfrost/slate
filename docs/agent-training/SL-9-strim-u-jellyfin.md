---
key: SL-9
title: "Стрім у Jellyfin"
areas: [app, docs, e2e, infra]
tests: 12
red: 723b172
pr: https://github.com/vshfrost/slate/pull/29
---

## Done when
- [ ] «Стрім» → TorrServer: назва будується сама (назва UA / EN · сезон · рік · якість), прелоад — тест на підробленому TorrServer
- [ ] `.strm` з адресою потоку пишеться в бібліотеку за форматом зі SL-1 (розділ нижче); серіал — по файлу на серію; оновлення бібліотеки Jellyfin — тест
- [ ] Базова адреса потоку в `.strm` і корінь теки `.strm` — окремі параметри конфігу, не адреса, якою slate ходить у TorrServer — тест
- [ ] Назви тек і файлів санітизуються: без `/` у сегменті, без пробілів по краях — тест
- [ ] Ручна перевірка на ТВ: серіал у Jellyfin — сезон із серіями (у SL-1 не перевірено)
- [ ] Запис в історію переглянутого: хто, що, якість, трекер, коли — тест
- [ ] Замір швидкості рою за 60 с після додавання → журнал замірів (пік < 5 Мбіт/с не пишеться) — тест
- [ ] Повідомлення «▶️ додано, за хвилину буде в Jellyfin» — тест
- [ ] Збій TorrServer чи Jellyfin → зрозуміле повідомлення, `.strm` без торента не лишається — тест

## Назви тестів
- test_segment_has_no_slash_and_no_edge_spaces
- test_long_segment_fits_file_name_limit
- test_stream_line_is_one_line_for_the_player
- test_library_name_is_one_title
- test_year_from_release_title
- test_movie_is_the_biggest_video_file
- test_movie_without_year_and_without_video
- test_episode_number_from_file_name
- test_series_entries_are_ordered_and_extras_skipped
- test_series_path_is_under_shows_with_year
- «Стрім» зберігає торент у TorrServer, кладе .strm з адресою для ТВ і перечитує Jellyfin
- серіал — по .strm на кожну серію в теці сезону

## Файли за шарами
- Тести: app/tests/acceptance/features/composition.feature, app/tests/acceptance/features/release_card.feature, app/tests/acceptance/features/stream_history.feature, app/tests/acceptance/features/stream_library.feature, app/tests/acceptance/features/stream_torrserver.feature, app/tests/acceptance/test_chat_access.py, app/tests/acceptance/test_composition.py, app/tests/acceptance/test_search.py, app/tests/support/library.py, app/tests/support/search.py, app/tests/support/torrents.py, app/tests/unit/domain/releases/test_library.py … ще 1
- Код: app/application/chat/use_cases.py, app/application/ports/library.py, app/application/ports/media.py, app/application/ports/searches.py, app/application/ports/torrents.py, app/application/ports/viewing.py, app/application/search/clicks.py, app/application/search/replies.py, app/application/search/run.py, app/application/stream/__init__.py, app/application/stream/measure.py, app/application/stream/replies.py … ще 24
- Конфіг: infra/compose.e2e.yaml, infra/compose.yaml
- Документація: docs/README.md, docs/architecture.md, docs/search.md, docs/stream.md, docs/testing.md

## Виправлення за рев'ю
- 50536f4 fix: назва з роздачі, коли твір із TMDB іншого року чи типу; коротші відрізки заміру (SL-9)

## git show
```
git show 723b172
git show b82699c
git show 66b0dd7
git show e1ed357
git show 50536f4
git show f5aab26
```
