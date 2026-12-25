---
key: SL-169
title: "Студія озвучення у видачі"
areas: [app, docs]
tests: 15
red: ba2860a
pr: https://github.com/vshfrost/slate/pull/376
---

## Done when
- [ ] доріжка мовою групи має назву `DVO - Chewey, Moon [Glass Moon]` → у рядку є «Glass Moon» (тест)
- [ ] назва доріжки `Kachur` → «Kachur» (тест)
- [ ] кілька доріжок цією мовою → усі студії через кому (тест)
- [ ] назва технічна (`AC3 5.1`, `Stereo`, `оригінальна доріжка`) чи порожня → студії нема, рядок як зараз (тест)
- [ ] борда й Telegram показують те саме (тест)
- [ ] довга назва обрізається, підпис Telegram не довший за ліміт (тест)
- [ ] `docs/search.md` описує, звідки береться студія

**Перевірка**
- [ ] CI на GitHub зелений; локально повний набір не запускаємо

## Назви тестів
- test_studio_from_the_track_name_is_shown_in_the_chat_text
- test_plain_track_name_is_the_studio
- test_several_tracks_in_the_language_list_all_studios_with_commas
- test_same_studio_on_two_tracks_is_listed_once
- test_board_and_chat_show_the_same_group_heading
- test_long_studio_name_is_cut_with_an_ellipsis
- test_technical_or_empty_track_names_leave_the_heading_as_before
- test_row_without_file_facts_has_no_studio
- test_track_of_another_language_does_not_give_its_studio
- test_telegram_caption_with_many_long_studios_fits_the_limit
- test_studio_in_square_brackets_after_the_voice_actors
- test_plain_name_is_the_studio
- test_studio_is_trimmed
- test_technical_or_empty_title_has_no_studio
- test_voice_actors_without_a_studio_in_brackets_have_no_studio

## Файли за шарами
- Тести: app/tests/unit/application/test_search_studio.py, app/tests/unit/domain/search/test_audio_studio.py
- Код: app/application/search/replies.py, app/domain/search/studio.py
- Документація: docs/search.md

## Коміти й файли (по порядку)
- ba2860a `test`: app/domain/search/studio.py, app/tests/unit/application/test_search_studio.py, app/tests/unit/domain/search/test_audio_studio.py
- 66f946f `feat`: app/application/search/replies.py, app/domain/search/studio.py
- 4adfa77 `refactor`: app/application/search/replies.py
- 2dd625b `test`: app/tests/unit/application/test_search_studio.py
- 0905e36 `docs`: docs/search.md

## Виправлення за рев'ю
—

## git show
```
git show ba2860a
git show 66f946f
git show 4adfa77
git show 2dd625b
git show 0905e36
```
