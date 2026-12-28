---
key: SL-203
title: "Українські 4K з «2xUkr» зникають з пошуку"
areas: [app, docs]
tests: 6
red: 4adc7a7
pr: https://github.com/vshfrost/slate/pull/454
---

## Done when
- [ ] `Dune: Part One (2021) BDRip 4K 2160p HDR H.265 2xUkr/Eng | Sub Eng` → мови `uk`, `en`; за мов `uk`, `ru` роздача варта перевірки (тест)
- [ ] `Dune: Part One (2021) UHD BDRemux 4K 2160p HDR Dolby Vision 2xUkr/Eng | Sub Eng` → те саме (тест)
- [ ] множник перед іншою мовою розпізнається: `3xRus`, `Ukr/2xEng` (тест)
- [ ] множник із кириличною «х» і назвою мови кирилицею: `2хУкр/Англ` → `uk`, `en` (тест)
- [ ] `2xEng` без інших мов, у налаштуваннях `uk`, `ru` → роздача й далі відсіюється (тест)
- [ ] `Sub 2xUkr/Eng` → це субтитри, мовою озвучення не стає (тест)
- [ ] `Ukr/Eng` без множника й `Ukraine` у назві → поведінка не змінюється (тест)
- [ ] пошук фільму, де є 1080p `Ukr/Eng` і придатна для стріму 4K `2xUkr/Eng` → українською радить 4K (тест)

## Назви тестів
- test_track_count_before_a_language_does_not_hide_it
- test_track_count_before_any_language_is_recognised
- test_track_count_with_cyrillic_x_and_cyrillic_names
- test_track_count_of_a_language_outside_the_list_is_still_not_checked
- test_track_count_inside_subtitles_does_not_name_a_voice_language
- test_languages_without_a_track_count_and_ukraine_stay_as_before

## Файли за шарами
- Тести: app/tests/acceptance/features/search_title_language.feature, app/tests/unit/domain/search/test_title_languages.py
- Код: app/domain/search/title_languages.py
- Документація: docs/search.md

## Коміти й файли (по порядку)
- 4adc7a7 `test`: app/tests/acceptance/features/search_title_language.feature, app/tests/unit/domain/search/test_title_languages.py
- 35fddb6 `fix`: app/domain/search/title_languages.py, docs/search.md
- 91ee4f7 `test`: app/tests/unit/domain/search/test_title_languages.py
- 46edc93 `test`: app/tests/acceptance/features/search_title_language.feature

## Виправлення за рев'ю
- 35fddb6 fix: мову озвучення в назві знаходимо й після кількості доріжок (2xUkr)

## git show
```
git show 4adc7a7
git show 35fddb6
git show 91ee4f7
git show 46edc93
```
