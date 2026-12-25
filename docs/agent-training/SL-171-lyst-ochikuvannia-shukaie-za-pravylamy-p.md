---
key: SL-171
title: "Лист очікування шукає за правилами пошуку"
areas: [app, docs, e2e]
tests: 19
red: 6c0b8de
pr: https://github.com/vshfrost/slate/pull/379
---

## Done when
**Пошук**
- [ ] ті самі роздачі й результати перевірок → лист вибирає для кожної мови те саме, що й пошук (тест)
- [ ] черга, зупинка для кожної мови й друга спроба для 4K — ті самі, що в пошуку; ліміту в 3 файли нема (тест)
- [ ] серіал → враховуються лише роздачі потрібного сезону (тест)
- [ ] стрім гальмуватиме → роздача не приходить як ▶️ (тест)

**Повідомлення**
- [ ] для мови вперше є ▶️ → повідомлення (тест)
- [ ] була 1080p Dolby Vision, з'явилась 4K HDR10 тією самою мовою → повідомлення (тест)
- [ ] українською вже повідомляли, з'явилась російською → повідомлення (тест)
- [ ] якість жодною мовою не краща → повідомлення нема, навіть якщо сідерів побільшало (тест)
- [ ] кілька мов знайшлись за одну перевірку → одне повідомлення, коли перевірку завершено (тест)
- [ ] є лише роздача для скачування → повідомлення нема; разом з ▶️ вона показується (тест)
- [ ] екранка → лише коли їх дозволено й звичайної нема; звичайна після екранки → повідомлення (тест)

**Робота за розкладом**
- [ ] після оновлення slate про вже надіслану якість удруге не пишемо (тест)
- [ ] перевірки листа тривають, людина почала пошук → її роздачі перевіряються першими (тест)
- [ ] перевірка тайтла ще триває, настав наступний час → друга така сама не стартує (тест)
- [ ] перезапуск slate посеред перевірки → вона завершується, повідомлення не дублюється (тест)
- [ ] `docs/waitlist.md` і `docs/search.md` описують спільні правила

**Перевірка**
…

## Назви тестів
- test_quality_follows_the_search_order_of_a_release
- test_language_without_a_sent_quality_is_new
- test_same_quality_is_not_an_improvement
- test_worse_quality_is_not_an_improvement
- test_4k_hdr10_beats_1080p_dolby_vision_in_the_same_language
- test_resolution_counts_before_hdr
- test_other_language_is_new_when_the_first_was_sent
- test_every_improved_language_is_listed_in_the_order_found
- test_regular_release_beats_a_screener_of_the_same_screen
- test_screener_never_beats_a_regular_release
- test_saved_quality_survives_a_json_round_trip
- test_old_key_is_read_for_the_default_order
- test_old_key_swaps_hdr_and_source_in_the_bitrate_mode
- test_old_key_without_the_screener_flag_is_a_regular_release
- test_old_key_of_a_screener
- test_unreadable_old_key_is_none
- test_old_key_is_the_baseline_for_a_language_without_a_sent_quality
- test_sent_quality_wins_over_the_old_key
- «2» (⬇️) з повідомлення листа кладе торент у qBittorrent і прибирає тайтл

## Файли за шарами
- Тести: app/tests/acceptance/features/wait_buttons.feature, app/tests/acceptance/features/wait_check.feature, app/tests/acceptance/features/wait_files.feature, app/tests/acceptance/features/wait_movie.feature, app/tests/acceptance/features/wait_notify.feature, app/tests/acceptance/features/wait_picks.feature, app/tests/acceptance/features/wait_schedule.feature, app/tests/acceptance/test_waitlist.py, app/tests/support/profile.py, app/tests/support/torrents.py, app/tests/unit/domain/waitlist/test_wait_picks.py, e2e/tests/waitlist-buttons.spec.ts … ще 2
- Код: app/application/ports/searches.py, app/application/ports/waitlist.py, app/application/search/check.py, app/application/search/replies.py, app/application/search/run.py, app/application/waitlist/check.py, app/application/waitlist/replies.py, app/bootstrap/container.py, app/bootstrap/worker.py, app/domain/waitlist/wait_picks.py, app/infrastructure/db/migrations/versions/0032_waitlist_search.py, app/infrastructure/db/search/repository.py … ще 2
- Документація: docs/architecture.md, docs/search.md, docs/waitlist.md

## Коміти й файли (по порядку)
- 6c0b8de `test`: app/application/search/check.py, app/application/waitlist/check.py, app/domain/waitlist/wait_picks.py, app/tests/acceptance/features/wait_buttons.feature, app/tests/acceptance/features/wait_check.feature, app/tests/acceptance/features/wait_files.feature, app/tests/acceptance/features/wait_movie.feature, app/tests/acceptance/features/wait_notify.feature … ще 7
- 3d28fed `feat`: app/application/ports/searches.py, app/application/search/check.py, app/application/search/replies.py, app/application/search/run.py, app/infrastructure/db/search/repository.py
- 1c6d281 `feat`: app/application/ports/waitlist.py, app/application/waitlist/check.py, app/application/waitlist/replies.py, app/bootstrap/container.py, app/bootstrap/worker.py, app/domain/waitlist/wait_picks.py, app/infrastructure/db/migrations/versions/0032_waitlist_search.py, app/infrastructure/db/waitlist/repository.py … ще 1
- df9271d `test`: app/tests/acceptance/features/wait_buttons.feature, app/tests/acceptance/features/wait_files.feature, app/tests/acceptance/features/wait_movie.feature, app/tests/acceptance/features/wait_notify.feature, app/tests/acceptance/features/wait_picks.feature, app/tests/acceptance/test_waitlist.py, app/tests/support/profile.py, app/tests/support/torrents.py
- 97037cd `docs`: docs/architecture.md, docs/search.md, docs/waitlist.md

## Виправлення за рев'ю
—

## git show
```
git show 6c0b8de
git show 3d28fed
git show 1c6d281
git show df9271d
git show 97037cd
```
